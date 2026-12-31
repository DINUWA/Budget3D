"""Evaluate the decoder on a nested lattice and extract its zero isosurface."""

# Grid evaluation is adapted from FlashVDM and modified for VecShape inference.
# Source: https://github.com/Tencent-Hunyuan/FlashVDM/blob/main/flashvdm_decoder/volume_decoders.py
# See NOTICE for the full FlashVDM license, attribution and scope.

from dataclasses import dataclass

import numpy as np
import torch
import trimesh
from skimage.measure import marching_cubes
from torch.nn import functional as F


def _surface_band(grid, level, width):
    sign = (grid + level).sign()
    band = grid.abs() < width
    for axis in range(3):
        length = grid.size(axis) - 1
        crossing = sign.narrow(axis, 0, length) != sign.narrow(axis, 1, length)
        band.narrow(axis, 0, length).logical_or_(crossing)
        band.narrow(axis, 1, length).logical_or_(crossing)
    return band


def _dilate(mask, radius):
    return F.max_pool3d(mask[None, None], 2 * radius + 1, stride=1, padding=radius)[0, 0]


def _batches(counts, budget):
    batch = []
    size = 0
    for count in counts:
        if batch and size + count >= budget:
            yield batch
            batch, size = [], 0
        batch.append(count)
        size += count
    if batch:
        yield batch


@dataclass
class SurfaceGrid:
    resolution: int
    min_resolution: int
    tiles_per_axis: int
    query_budget: int
    spatial_bins: int
    bounds: float
    band_width: float
    iso_level: float

    def _coarse(self, field, shape_features, tile):
        n = self.tiles_per_axis
        side = n * tile
        axis = np.linspace(-self.bounds, self.bounds, side, dtype=np.float32)
        axis = torch.as_tensor(axis, dtype=shape_features.dtype, device=shape_features.device)
        xyz = torch.stack(torch.meshgrid(axis, axis, axis, indexing="ij"), dim=-1)
        blocks = xyz.reshape(n, tile, n, tile, n, tile, 3).permute(0, 2, 4, 1, 3, 5, 6)
        batches = blocks.reshape(n**3, tile**3, 3).split(max(1, self.query_budget // tile**3))
        values = torch.cat([
            field(batch, shape_features.expand(len(batch), -1, -1), chunk_size=self.query_budget)
            for batch in batches
        ])
        ordered = values.reshape(n, n, n, tile, tile, tile).permute(0, 3, 1, 4, 2, 5)
        return ordered.reshape(side, side, side).tanh()

    def _refine(self, grid, field, shape_features, final):
        size = 2 * grid.size(0) - 1
        band = _surface_band(grid, self.iso_level, self.band_width).to(grid.dtype)
        seeds = grid.new_zeros(size, size, size)
        seeds[::2, ::2, ::2] = band if final else _dilate(band, 1)
        selected = torch.where(_dilate(seeds, 2 if final else 1) > 0)
        del band, seeds
        result = F.interpolate(grid[None, None], scale_factor=size / grid.size(0), mode="nearest")[0, 0].to(grid.dtype)
        if not selected[0].numel():
            return result
        xyz = torch.stack(selected, dim=-1) * (2 * self.bounds / (size - 1)) - self.bounds
        low = xyz.amin(dim=0)
        span = (xyz.amax(dim=0) - low).clamp_min(torch.finfo(xyz.dtype).tiny)
        n = self.spatial_bins
        bins = ((xyz - low) / span * (n - 0.001)).floor().long()
        labels, order = ((bins[:, 0] * n + bins[:, 1]) * n + bins[:, 2]).sort()
        counts = labels.unique_consecutive(return_counts=True)[1].tolist()
        points = xyz[order][None]
        del xyz, bins, labels
        values = grid.new_empty(order.numel())
        batches = []
        offset = 0
        for batch in _batches(counts, self.query_budget):
            end = offset + sum(batch)
            batches.append((offset, end, batch))
            offset = end
        # Evaluate larger batches first so smaller batches can reuse their allocations.
        for start, end, batch in sorted(batches, key=lambda item: item[1] - item[0], reverse=True):
            values[order[start:end]] = field(
                points[:, start:end], shape_features, batch, chunk_size=self.query_budget
            )[0].tanh()
        result[selected] = values
        return result

    def sample(self, field, shape_features, progress):
        coarse = self.resolution
        depth = 0
        if min(self.resolution, self.min_resolution, self.tiles_per_axis, self.query_budget, self.spatial_bins) < 1:
            raise ValueError("Grid dimensions and query budget must be positive")
        while coarse // 2 >= self.min_resolution:
            coarse //= 2
            depth += 1
        tile = round(coarse / self.tiles_per_axis)
        if tile * self.tiles_per_axis < 2:
            raise ValueError("The coarse lattice must contain at least two points per axis")
        grid = self._coarse(field, shape_features, tile)
        for level in range(depth):
            grid = self._refine(grid, field, shape_features, final=level + 1 == depth)
            progress((level + 1) / depth)
        return grid

    def extract(self, grid):
        volume = (-grid).float().cpu().numpy()
        vertices, faces, _, _ = marching_cubes(volume, level=self.iso_level, method="lewiner")
        # The checkpoint's coordinate system uses the nominal resolution, including the endpoint.
        vertices = vertices.astype(np.float64) / (self.resolution + 1) * (2 * self.bounds) - self.bounds
        # Negating grid puts inside < 0, so marching_cubes' default descent winding already faces outward.
        return trimesh.Trimesh(vertices, faces)
