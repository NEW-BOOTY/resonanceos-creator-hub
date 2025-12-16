import React, { useEffect, useMemo, useState } from "react";

const API = "/api"; // nginx proxies to backend

function jsonHeaders(token) {
  const h = { "content-type": "application/json" };
  if (token) h["Authorization"] = `Bearer ${token}`;
  return h;
}

async function jfetch(path, opts = {}) {
  const res = await fetch(`${API}${path}`, opts);
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
  if (!res.ok) throw new Error(data?.detail || data?.error || `HTTP ${res.status}`);
  return data;
}

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("rch_token") || "");
  const [me, setMe] = useState(null);

  const [email, setEmail] = useState("creator@demo.local");
  const [password, setPassword] = useState("CreatorPass123!");
  const [status, setStatus] = useState("");

  const [assets, setAssets] = useState([]);
  const [licenseToken, setLicenseToken] = useState("");
  const [verifyResult, setVerifyResult] = useState(null);

  const [ledger, setLedger] = useState(null);
  const [prov, setProv] = useState(null);
  const [provAssetId, setProvAssetId] = useState("");

  const authed = useMemo(() => !!token, [token]);

  async function doLogin() {
    setStatus("Logging in...");
    try {
      const data = await jfetch("/auth/login", {
        method: "POST",
        headers: jsonHeaders(),
        body: JSON.stringify({ email, password })
      });
      localStorage.setItem("rch_token", data.token);
      setToken(data.token);
      setMe(data.user);
      setStatus("GOT UM. Logged in.");
    } catch (e) {
      setStatus(`TRY AGAIN. ${e.message}`);
    }
  }

  async function refreshAssets() {
    try {
      const data = await jfetch("/assets/list", { headers: jsonHeaders(token) });
      setAssets(data.assets || []);
    } catch (e) {
      setStatus(`Assets error: ${e.message}`);
    }
  }

  async function buy(assetId) {
    setStatus("Purchasing...");
    try {
      const data = await jfetch("/marketplace/purchase", {
        method: "POST",
        headers: jsonHeaders(token),
        body: JSON.stringify({ asset_id: assetId })
      });
      setLicenseToken(data.license_token || "");
      setStatus(`GOT UM. Purchased order_id=${data.order_id || data.order}`);
      await refreshLedger();
    } catch (e) {
      setStatus(`TRY AGAIN. ${e.message}`);
    }
  }

  async function verifyLicense() {
    setVerifyResult(null);
    try {
      const data = await jfetch("/licensing/verify", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(licenseToken)
      });
      setVerifyResult(data);
    } catch (e) {
      setVerifyResult({ valid: false, error: e.message });
    }
  }

  async function refreshLedger() {
    try {
      const data = await jfetch("/royalties/ledger", { headers: jsonHeaders(token) });
      setLedger(data);
    } catch (e) {
      setStatus(`Ledger error: ${e.message}`);
    }
  }

  async function fetchProvenance() {
    setProv(null);
    try {
      const id = parseInt(provAssetId, 10);
      if (!id) throw new Error("Enter a valid asset id");
      const data = await jfetch(`/provenance/asset/${id}`, { headers: jsonHeaders(token) });
      setProv(data);
    } catch (e) {
      setStatus(`Provenance error: ${e.message}`);
    }
  }

  useEffect(() => {
    if (authed) {
      refreshAssets();
      refreshLedger();
    }
  }, [authed]);

  return (
    <div className="wrap">
      <div className="card">
        <h2 style={{ marginTop: 0 }}>ResonanceOS Creator Hub</h2>
        <div className="row">
          <span className="pill">Licensing</span>
          <span className="pill">Subscriptions</span>
          <span className="pill">Marketplace</span>
          <span className="pill">Royalties</span>
          <span className="pill">Provenance Graph</span>
        </div>
        <p style={{ opacity: 0.85 }}>
          Demo UI. Use seeded accounts:
          <span className="mono"> creator@demo.local / CreatorPass123!</span> and
          <span className="mono"> buyer@demo.local / BuyerPass123!</span>
        </p>
        <div className="mono">{status}</div>
      </div>

      {!authed ? (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>Login</h3>
          <div className="grid2">
            <div>
              <label>Email</label>
              <input value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label>Password</label>
              <input value={password} type="password" onChange={(e) => setPassword(e.target.value)} />
            </div>
          </div>
          <div style={{ marginTop: 12 }}>
            <button onClick={doLogin}>Login</button>
          </div>
        </div>
      ) : (
        <>
          <div className="card">
            <div className="row" style={{ justifyContent: "space-between", width: "100%" }}>
              <div>
                <h3 style={{ marginTop: 0, marginBottom: 6 }}>Marketplace</h3>
                <div className="mono">Logged in.</div>
              </div>
              <div>
                <button onClick={() => { localStorage.removeItem("rch_token"); setToken(""); setMe(null); }}>
                  Logout
                </button>
              </div>
            </div>

            <button onClick={refreshAssets}>Refresh assets</button>

            {assets.map((a) => (
              <div key={a.id} className="card" style={{ margin: "12px 0" }}>
                <div className="row" style={{ justifyContent: "space-between", width: "100%" }}>
                  <div>
                    <div style={{ fontSize: 18, fontWeight: 700 }}>{a.title}</div>
                    <div style={{ opacity: 0.85 }}>{a.description}</div>
                    <div className="mono">asset_id={a.id} • type={a.asset_type} • price_cents={a.price_cents}</div>
                    <div className="mono">provenance={a.provenance_mark}</div>
                  </div>
                  <div style={{ minWidth: 160 }}>
                    <button onClick={() => buy(a.id)}>Buy + License</button>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>License Verification</h3>
            <textarea rows={5} value={licenseToken} onChange={(e) => setLicenseToken(e.target.value)} placeholder="Paste license token here..." />
            <div style={{ marginTop: 10 }}>
              <button onClick={verifyLicense}>Verify</button>
            </div>
            {verifyResult && <div className="mono" style={{ marginTop: 10 }}>{JSON.stringify(verifyResult, null, 2)}</div>}
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Royalties Ledger</h3>
            <button onClick={refreshLedger}>Refresh ledger</button>
            {ledger && (
              <>
                <div className="mono" style={{ marginTop: 10 }}>balance_cents={ledger.balance_cents}</div>
                <div className="mono" style={{ marginTop: 10 }}>{JSON.stringify(ledger.entries.slice(0, 20), null, 2)}</div>
              </>
            )}
          </div>

          <div className="card">
            <h3 style={{ marginTop: 0 }}>Provenance Graph</h3>
            <div className="grid2">
              <div>
                <label>Asset ID</label>
                <input value={provAssetId} onChange={(e) => setProvAssetId(e.target.value)} placeholder="e.g., 1" />
              </div>
              <div style={{ display: "flex", alignItems: "flex-end" }}>
                <button onClick={fetchProvenance}>Fetch provenance paths</button>
              </div>
            </div>
            {prov && <div className="mono" style={{ marginTop: 10 }}>{JSON.stringify(prov, null, 2)}</div>}
          </div>
        </>
      )}
    </div>
  );
}
