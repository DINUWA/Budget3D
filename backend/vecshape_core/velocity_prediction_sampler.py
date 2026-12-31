import numpy as np
import torch


def sample_velocity(model, latents, cond, *, steps, guidance_scale, training_timesteps, sequential, progress):
    """Euler sampling with image-conditioned tokens first in the CFG batch."""
    sigmas = torch.from_numpy(np.linspace(0, 1, steps)).to(device=latents.device, dtype=torch.float32)
    timesteps = sigmas * training_timesteps
    delta_sigmas = torch.cat((sigmas[1:], sigmas.new_ones(1))) - sigmas
    use_cfg = guidance_scale > 0
    if not use_cfg:
        cond = cond[:1]
    for index, (t, dt) in enumerate(zip(timesteps, delta_sigmas)):
        # Split classifier-free guidance to halve peak activation size on larger jobs.
        if use_cfg and sequential:
            timestep = t.expand(1).to(latents.dtype) / training_timesteps
            v_cond = model(latents, timestep, cond[:1])
            v_uncond = model(latents, timestep, cond[1:])
        else:
            model_input = torch.cat((latents, latents)) if use_cfg else latents
            timestep = t.expand(len(model_input)).to(latents.dtype) / training_timesteps
            velocity = model(model_input, timestep, cond)
            if use_cfg:
                v_cond, v_uncond = velocity.chunk(2)
        if use_cfg:
            velocity = v_uncond + guidance_scale * (v_cond - v_uncond)
        latents = (latents.float() + dt * velocity).to(velocity.dtype)
        progress((index + 1) / steps)
    return latents
