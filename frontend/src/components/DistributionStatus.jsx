import React, { useEffect, useRef, useState } from "react";

export default function DistributionStatus({ si, busy }) {
  const [status, setStatus] = useState(null);
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  const progress = useRef(null);
  async function run(action) {
    setPending(true);
    setFailed(false);
    if (action === "install") progress.current.showModal();
    try { setStatus(await window.budget3d.distribution(action)); }
    catch { setFailed(true); }
    finally {
      progress.current?.close();
      setPending(false);
    }
  }
  useEffect(() => {
    let active = true;
    window.budget3d.distribution().then(
      result => { if (active) setStatus(result); },
      () => { if (active) setStatus({}); }
    );
    return () => { active = false; };
  }, []);

  const labels = si ? {
    preview: "පෙරදසුන", valid: "වලංගුයි", missing: "බලපත්‍රයක් නැත",
    expired: "කල් ඉකුත් වී ඇත", invalid: "තහවුරු කළ නොහැක",
    disabled: "යාවත්කාලීන පරීක්ෂාව අක්‍රියයි", current: "නවතම අනුවාදය",
    available: "නව අනුවාදයක් ඇත", unavailable: "පරීක්ෂා කළ නොහැක",
  } : {
    preview: "Preview", valid: "Valid", missing: "No license found",
    expired: "Expired", invalid: "Could not verify",
    disabled: "Update checks disabled", current: "Up to date",
    available: "Update available", unavailable: "Check unavailable",
  };
  const label = item => status ? labels[item?.state] || labels.unavailable : "…";
  return (
    <div id="distribution-status" role="status">
      <div className="prop-row">
        <span className="prop-key">Studio {status?.version}</span>
        <span className="prop-val">{label(status?.update)} {status?.update?.version}</span>
      </div>
      <div className="prop-row">
        <span className="prop-key">{si ? "බලපත්‍රය" : "License"}</span>
        <span className="prop-val">{label(status?.license)}
          {status?.license?.expires && " · " + new Date(status.license.expires * 1000).toLocaleDateString()}
        </span>
      </div>
      <div className="prop-row">
        {status?.license && status.license.state !== "preview" &&
          <button className="btn-ghost" id="activate-license" disabled={pending} onClick={() => run("activate")}>
            {si ? "බලපත්‍රය සක්‍රිය කරන්න හෝ අලුත් කරන්න" : "Activate or renew"}
          </button>}
        {status?.update && status.update.state !== "disabled" &&
          <button className="btn-ghost" id="refresh-update" disabled={pending} onClick={() => run("refresh")}>
            {si ? "යාවත්කාලීන බලන්න" : "Check for updates"}
          </button>}
        {status?.update?.installable &&
          <button className="btn-cosmic compact" id="install-update" disabled={busy || pending} onClick={() => run("install")}>
            {si ? "ස්ථාපනය කර නැවත අරඹන්න" : "Install and restart"}
          </button>}
      </div>
      {status?.update?.state === "available" && !status.update.installable &&
        <p>{si ? "මෙම අනුවාදයට සම්පූර්ණ installer එක අවශ්‍යයි." : "Use the full installer for this version."}</p>}
      {failed && <p role="alert">{si ? "ක්‍රියාව අසාර්ථකයි. ගොනුව සහ සම්බන්ධතාවය බලන්න."
        : "Could not complete the request. Check the signed file, license dates or connection."}</p>}
      <dialog ref={progress} onCancel={e => e.preventDefault()}>
        {si ? "යාවත්කාලීනය සත්‍යාපනය කරමින්…" : "Preparing and verifying the update…"}
      </dialog>
    </div>
  );
}
