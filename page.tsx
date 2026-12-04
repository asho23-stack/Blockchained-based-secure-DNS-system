"use client";

import { useEffect, useState, useCallback } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ── types ──────────────────────────────────────────────────────────────────
interface Stats {
  total_requests: number;
  total_anomalies: number;
  anomaly_rate: number;
  high_severity: number;
  medium_severity: number;
  low_severity: number;
  unacknowledged: number;
  last_alert_time: string | null;
}

interface Alert {
  id: number;
  timestamp: string;
  method: string;
  path: string;
  status_code: number;
  response_time: number;
  client_ip: string;
  anomaly_score: number;
  severity: "HIGH" | "MEDIUM" | "LOW";
  acknowledged: boolean;
}

interface ManualForm {
  method: string;
  path: string;
  status_code: number;
  response_time_ms: number;
  request_size: number;
  response_size: number;
  client_ip: string;
}

interface ManualResult {
  is_anomaly: boolean;
  anomaly_score: number;
  severity: string;
  message: string;
}

// ── severity badge ─────────────────────────────────────────────────────────
function SeverityBadge({ s }: { s: string }) {
  const styles: Record<string, string> = {
    HIGH:   "bg-red-500/20 text-red-400 border border-red-500/40",
    MEDIUM: "bg-yellow-500/20 text-yellow-400 border border-yellow-500/40",
    LOW:    "bg-blue-500/20 text-blue-400 border border-blue-500/40",
    NONE:   "bg-green-500/20 text-green-400 border border-green-500/40",
  };
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-mono font-bold ${styles[s] ?? styles.LOW}`}>
      {s}
    </span>
  );
}

// ── stat card ──────────────────────────────────────────────────────────────
function StatCard({
  label, value, sub, color,
}: { label: string; value: string | number; sub?: string; color: string }) {
  return (
    <div className={`rounded-xl border ${color} p-4 flex flex-col gap-1`}>
      <span className="text-xs text-gray-400 uppercase tracking-widest">{label}</span>
      <span className="text-3xl font-bold font-mono">{value}</span>
      {sub && <span className="text-xs text-gray-500">{sub}</span>}
    </div>
  );
}

// ── main page ──────────────────────────────────────────────────────────────
export default function AnomalyDashboard() {
  const [stats, setStats]         = useState<Stats | null>(null);
  const [alerts, setAlerts]       = useState<Alert[]>([]);
  const [loading, setLoading]     = useState(true);
  const [unackedOnly, setUnackedOnly] = useState(false);
  const [severity, setSeverity]   = useState("");
  const [manualForm, setManualForm] = useState<ManualForm>({
    method: "GET", path: "/dns/lookup", status_code: 200,
    response_time_ms: 120, request_size: 0, response_size: 500,
    client_ip: "192.168.1.1",
  });
  const [manualResult, setManualResult] = useState<ManualResult | null>(null);
  const [manualLoading, setManualLoading] = useState(false);
  const [tab, setTab] = useState<"alerts" | "manual">("alerts");

  // ── fetch ────────────────────────────────────────────────────────────────
  const fetchData = useCallback(async () => {
    try {
      const [sRes, aRes] = await Promise.all([
        fetch(`${API}/anomaly/stats`),
        fetch(
          `${API}/anomaly/alerts?limit=50&offset=0` +
          (unackedOnly ? "&unacked_only=true" : "") +
          (severity ? `&severity=${severity}` : "")
        ),
      ]);
      if (sRes.ok) setStats(await sRes.json());
      if (aRes.ok) setAlerts(await aRes.json());
    } catch (e) {
      console.error("Failed to fetch anomaly data", e);
    } finally {
      setLoading(false);
    }
  }, [unackedOnly, severity]);

  useEffect(() => { fetchData(); }, [fetchData]);

  // Auto-refresh every 15 s
  useEffect(() => {
    const t = setInterval(fetchData, 15000);
    return () => clearInterval(t);
  }, [fetchData]);

  // ── acknowledge ──────────────────────────────────────────────────────────
  const ack = async (id: number) => {
    await fetch(`${API}/anomaly/alerts/${id}/acknowledge`, { method: "POST" });
    fetchData();
  };
  const ackAll = async () => {
    await fetch(`${API}/anomaly/alerts/acknowledge-all`, { method: "POST" });
    fetchData();
  };

  // ── manual check ─────────────────────────────────────────────────────────
  const runManualCheck = async () => {
    setManualLoading(true);
    setManualResult(null);
    try {
      const res = await fetch(`${API}/anomaly/check`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(manualForm),
      });
      setManualResult(await res.json());
    } catch (e) {
      console.error(e);
    } finally {
      setManualLoading(false);
    }
  };

  // ── render ────────────────────────────────────────────────────────────────
  return (
    <div className="min-h-screen bg-[#0a0d14] text-gray-100 p-6 font-sans">

      {/* Header */}
      <div className="flex items-center justify-between mb-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <span className="text-cyan-400">⬡</span> Anomaly Detection
          </h1>
          <p className="text-gray-400 text-sm mt-1">
            Real-time ML monitoring of ChainDNS API traffic
          </p>
        </div>
        <div className="flex items-center gap-3">
          {stats && stats.unacknowledged > 0 && (
            <span className="animate-pulse text-xs bg-red-500/20 text-red-400 border border-red-500/40 px-3 py-1 rounded-full font-mono">
              {stats.unacknowledged} unacknowledged
            </span>
          )}
          <button
            onClick={fetchData}
            className="text-xs bg-gray-800 hover:bg-gray-700 border border-gray-700 px-3 py-1.5 rounded-lg transition"
          >
            ↻ Refresh
          </button>
        </div>
      </div>

      {/* Stat cards */}
      {loading ? (
        <div className="text-gray-500 text-sm mb-8">Loading stats…</div>
      ) : stats ? (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
          <StatCard label="Total Requests"  value={stats.total_requests}
            color="border-gray-700/50" />
          <StatCard label="Anomalies"       value={stats.total_anomalies}
            sub={`${stats.anomaly_rate}% of traffic`}
            color="border-yellow-500/30 text-yellow-300" />
          <StatCard label="High Severity"   value={stats.high_severity}
            color="border-red-500/30 text-red-300" />
          <StatCard label="Unacknowledged"  value={stats.unacknowledged}
            sub={stats.last_alert_time
              ? `Last: ${new Date(stats.last_alert_time).toLocaleTimeString()}`
              : "No alerts yet"}
            color="border-cyan-500/30 text-cyan-300" />
        </div>
      ) : (
        <div className="text-red-400 text-sm mb-8">
          ⚠ Could not reach backend. Make sure FastAPI is running on port 8000.
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-2 mb-6 border-b border-gray-800">
        {(["alerts", "manual"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition -mb-px ${
              tab === t
                ? "border-cyan-400 text-cyan-400"
                : "border-transparent text-gray-500 hover:text-gray-300"
            }`}
          >
            {t === "alerts" ? "🚨 Alert Log" : "🔬 Manual Test"}
          </button>
        ))}
      </div>

      {/* ── ALERTS TAB ─────────────────────────────────────────────────── */}
      {tab === "alerts" && (
        <>
          {/* Filters */}
          <div className="flex flex-wrap gap-3 mb-4">
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="bg-gray-800 border border-gray-700 text-sm rounded-lg px-3 py-1.5 text-gray-200"
            >
              <option value="">All Severities</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="LOW">LOW</option>
            </select>
            <label className="flex items-center gap-2 text-sm text-gray-400 cursor-pointer">
              <input
                type="checkbox"
                checked={unackedOnly}
                onChange={(e) => setUnackedOnly(e.target.checked)}
                className="accent-cyan-400"
              />
              Unacknowledged only
            </label>
            <button
              onClick={ackAll}
              className="ml-auto text-xs bg-gray-800 hover:bg-gray-700 border border-gray-700 px-3 py-1.5 rounded-lg transition"
            >
              ✓ Acknowledge All
            </button>
          </div>

          {/* Table */}
          <div className="overflow-x-auto rounded-xl border border-gray-800">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-xs text-gray-500 uppercase tracking-wider bg-gray-900/60">
                  {["Time","Method","Path","Status","Latency","IP","Score","Severity",""].map((h) => (
                    <th key={h} className="px-4 py-3 text-left font-medium">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {alerts.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="text-center text-gray-600 py-12">
                      No alerts found 🎉
                    </td>
                  </tr>
                ) : alerts.map((a) => (
                  <tr
                    key={a.id}
                    className={`border-t border-gray-800/60 hover:bg-gray-800/30 transition ${
                      a.acknowledged ? "opacity-40" : ""
                    }`}
                  >
                    <td className="px-4 py-3 font-mono text-xs text-gray-400 whitespace-nowrap">
                      {new Date(a.timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-3">
                      <span className="font-mono text-xs bg-gray-800 px-2 py-0.5 rounded">
                        {a.method}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-cyan-300 max-w-[180px] truncate">
                      {a.path}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">
                      <span className={a.status_code >= 400 ? "text-red-400" : "text-green-400"}>
                        {a.status_code}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-gray-300">
                      {a.response_time.toFixed(0)}ms
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-gray-400">
                      {a.client_ip}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs">
                      <div className="flex items-center gap-2">
                        <div className="w-16 h-1.5 bg-gray-700 rounded-full overflow-hidden">
                          <div
                            className={`h-full rounded-full ${
                              a.anomaly_score >= 0.7 ? "bg-red-500" :
                              a.anomaly_score >= 0.4 ? "bg-yellow-500" : "bg-blue-500"
                            }`}
                            style={{ width: `${a.anomaly_score * 100}%` }}
                          />
                        </div>
                        <span>{(a.anomaly_score * 100).toFixed(0)}%</span>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <SeverityBadge s={a.severity} />
                    </td>
                    <td className="px-4 py-3">
                      {!a.acknowledged && (
                        <button
                          onClick={() => ack(a.id)}
                          className="text-xs text-gray-500 hover:text-cyan-400 transition font-mono"
                        >
                          ack
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {/* ── MANUAL TEST TAB ────────────────────────────────────────────── */}
      {tab === "manual" && (
        <div className="grid md:grid-cols-2 gap-6">
          {/* Form */}
          <div className="bg-gray-900/50 border border-gray-800 rounded-xl p-5">
            <h2 className="text-sm font-semibold text-gray-300 mb-4 uppercase tracking-wider">
              Simulate a Request
            </h2>
            <div className="grid grid-cols-2 gap-3">
              {[
                { key: "method", label: "Method", type: "text", placeholder: "GET" },
                { key: "path", label: "Path", type: "text", placeholder: "/dns/lookup" },
                { key: "status_code", label: "Status Code", type: "number", placeholder: "200" },
                { key: "response_time_ms", label: "Response Time (ms)", type: "number", placeholder: "120" },
                { key: "request_size", label: "Request Size (bytes)", type: "number", placeholder: "0" },
                { key: "response_size", label: "Response Size (bytes)", type: "number", placeholder: "500" },
                { key: "client_ip", label: "Client IP", type: "text", placeholder: "192.168.1.1" },
              ].map(({ key, label, type, placeholder }) => (
                <div key={key} className="flex flex-col gap-1">
                  <label className="text-xs text-gray-500 uppercase tracking-wider">{label}</label>
                  <input
                    type={type}
                    value={(manualForm as any)[key]}
                    onChange={(e) =>
                      setManualForm((f) => ({
                        ...f,
                        [key]: type === "number" ? Number(e.target.value) : e.target.value,
                      }))
                    }
                    placeholder={placeholder}
                    className="bg-gray-800 border border-gray-700 rounded-lg px-3 py-1.5 text-sm font-mono text-gray-200 focus:outline-none focus:border-cyan-500/60"
                  />
                </div>
              ))}
            </div>
            <button
              onClick={runManualCheck}
              disabled={manualLoading}
              className="mt-5 w-full bg-cyan-500 hover:bg-cyan-400 disabled:opacity-50 text-black font-bold text-sm py-2.5 rounded-lg transition font-mono tracking-wider"
            >
              {manualLoading ? "Analyzing…" : "▶ ANALYZE TRAFFIC"}
            </button>
          </div>

          {/* Result */}
          <div className="bg-gray-900/50 border border-gray-800 rounded-xl p-5 flex flex-col justify-center items-center min-h-[280px]">
            {!manualResult ? (
              <div className="text-center text-gray-600">
                <div className="text-4xl mb-3">🔬</div>
                <p className="text-sm">Fill in the form and click Analyze</p>
              </div>
            ) : (
              <div className="text-center w-full">
                <div className={`text-6xl mb-4 ${manualResult.is_anomaly ? "animate-pulse" : ""}`}>
                  {manualResult.is_anomaly ? "⚠" : "✅"}
                </div>
                <p className={`text-xl font-bold font-mono mb-2 ${
                  manualResult.is_anomaly ? "text-red-400" : "text-green-400"
                }`}>
                  {manualResult.is_anomaly ? "ANOMALY DETECTED" : "NORMAL TRAFFIC"}
                </p>
                <p className="text-sm text-gray-400 mb-5">{manualResult.message}</p>

                <div className="grid grid-cols-2 gap-3 text-left">
                  <div className="bg-gray-800/60 rounded-lg p-3">
                    <div className="text-xs text-gray-500 mb-1">Anomaly Score</div>
                    <div className="font-mono font-bold text-lg">
                      {(manualResult.anomaly_score * 100).toFixed(1)}%
                    </div>
                    <div className="mt-2 h-2 bg-gray-700 rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-700 ${
                          manualResult.anomaly_score >= 0.7 ? "bg-red-500" :
                          manualResult.anomaly_score >= 0.4 ? "bg-yellow-500" : "bg-green-500"
                        }`}
                        style={{ width: `${manualResult.anomaly_score * 100}%` }}
                      />
                    </div>
                  </div>
                  <div className="bg-gray-800/60 rounded-lg p-3">
                    <div className="text-xs text-gray-500 mb-1">Severity</div>
                    <div className="mt-1">
                      <SeverityBadge s={manualResult.severity} />
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

    </div>
  );
}
