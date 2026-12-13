import React, { useEffect, useState } from "react";

export default function DistributionStatus({ si }) {
  const [status, setStatus] = useState(null);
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
        <span className="prop-val">{label(status?.license)}</span>
      </div>
    </div>
  );
}
