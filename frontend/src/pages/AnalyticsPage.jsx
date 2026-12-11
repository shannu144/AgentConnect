import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../components/UI';

export function AnalyticsPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.getAnalyticsOverview();
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading) return <LoadingSpinner label="Computing routing analytics..." />;
  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!data) return null;

  const logs = data.recent_routing_decisions || [];
  const notified = logs.filter((l) => l.decision === 'notified').length;
  const below = logs.filter((l) => l.decision === 'below_threshold').length;
  const excluded = logs.filter((l) => l.decision === 'excluded').length;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Routing Analytics & Audit Logs</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Precision metrics, stage-by-stage filtering breakdown, and candidate scoring telemetry.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <Card className="p-4">
          <div className="text-xs text-slate-500">Routing Accuracy Proxy</div>
          <div className="mt-1 text-2xl font-bold">{Math.round(data.routing_accuracy_proxy * 100)}%</div>
          <div className="text-[11px] text-slate-500">Opened / Notified</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-slate-500">Recent Notified</div>
          <div className="mt-1 text-2xl font-bold text-emerald-600">{notified}</div>
          <div className="text-[11px] text-slate-500">Passed threshold (≥ 0.75)</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-slate-500">Filtered Below Threshold</div>
          <div className="mt-1 text-2xl font-bold text-slate-600 dark:text-slate-300">{below}</div>
          <div className="text-[11px] text-slate-500">Prevented irrelevant spam</div>
        </Card>
        <Card className="p-4">
          <div className="text-xs text-slate-500">Stage 1 SQL Excluded</div>
          <div className="mt-1 text-2xl font-bold text-rose-600">{excluded}</div>
          <div className="text-[11px] text-slate-500">Blocked / Inactive / Expired</div>
        </Card>
      </div>

      <Card className="overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <h2 className="text-base font-semibold">Routing Decision Log</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500 dark:bg-slate-950/60 dark:text-slate-400">
              <tr>
                <th className="px-4 py-3 font-semibold">Candidate</th>
                <th className="px-4 py-3 font-semibold">Stage</th>
                <th className="px-4 py-3 font-semibold">Cosine</th>
                <th className="px-4 py-3 font-semibold">Category</th>
                <th className="px-4 py-3 font-semibold">Final Score</th>
                <th className="px-4 py-3 font-semibold">Mode</th>
                <th className="px-4 py-3 font-semibold">Decision</th>
                <th className="px-4 py-3 font-semibold">Post</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {logs.map((l) => (
                <tr key={l.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-medium">
                    <div>{l.candidate_company}</div>
                    <div className="text-[11px] text-slate-500">{l.candidate_industry}</div>
                  </td>
                  <td className="px-4 py-3">{l.stage_reached}</td>
                  <td className="px-4 py-3 font-mono">
                    {l.cosine_similarity !== null ? l.cosine_similarity.toFixed(2) : '—'}
                  </td>
                  <td className="px-4 py-3 font-mono">
                    {l.category_score !== null ? l.category_score.toFixed(2) : '—'}
                  </td>
                  <td className="px-4 py-3 font-mono font-semibold">
                    {l.final_score !== null ? l.final_score.toFixed(2) : '—'}
                  </td>
                  <td className="px-4 py-3">
                    <Badge variant="purple">{l.reranker_mode}</Badge>
                  </td>
                  <td className="px-4 py-3">
                    <Badge
                      variant={
                        l.decision === 'notified'
                          ? 'green'
                          : l.decision === 'below_threshold'
                          ? 'neutral'
                          : 'red'
                      }
                    >
                      {l.decision}
                    </Badge>
                  </td>
                  <td className="px-4 py-3">
                    <Link
                      to={`/posts/${l.post_id}`}
                      className="font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
                    >
                      Inspect
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
