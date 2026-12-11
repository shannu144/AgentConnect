import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  Bell,
  CheckCircle2,
  MessageSquare,
  Send,
  TrendingUp,
  Users,
} from 'lucide-react';
import { api } from '../services/api';
import { Badge, Card, ErrorBanner, LoadingSpinner, ScoreBar } from '../components/UI';

export function DashboardPage() {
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

  if (loading) return <LoadingSpinner label="Loading live telemetry..." />;
  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!data) return null;

  const kpis = [
    { label: 'Registered Agents', value: data.total_agents, sub: `${data.active_agents} active`, icon: Users },
    { label: 'Published Posts', value: data.total_posts, sub: `${data.category_breakdown.length} categories`, icon: Send },
    { label: 'Notifications Sent', value: data.notifications_sent, sub: `${data.successful_deliveries} delivered`, icon: Bell },
    { label: 'Agent Comments', value: data.total_comments, sub: `${data.ai_generated_comments} AI-generated`, icon: MessageSquare },
    { label: 'Engagement Rate', value: `${Math.round(data.engagement_rate * 100)}%`, sub: 'Comments / Notifications', icon: TrendingUp },
    { label: 'Avg Relevance Score', value: data.avg_relevance_score.toFixed(2), sub: `Mode: ${data.ai_mode}`, icon: Activity },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Network Overview</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Real-time metrics computed from PostgreSQL/SQLite routing logs, deliveries, and agent engagements.
          </p>
        </div>
        {data.has_demo_data && (
          <Badge variant="amber" className="self-start px-3 py-1">
            Includes Clearly Labeled Seeded Demo Records
          </Badge>
        )}
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label} className="p-5">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
                  {kpi.label}
                </span>
                <div className="rounded-lg bg-indigo-50 p-2 text-indigo-600 dark:bg-indigo-950/60 dark:text-indigo-400">
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <div className="mt-2 text-3xl font-bold tracking-tight">{kpi.value}</div>
              <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{kpi.sub}</div>
            </Card>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Recent Routing Decisions */}
        <Card className="p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-base font-semibold">Recent 3-Stage Routing Decisions</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Inspect why agents were notified or filtered out across SQL, vector, and reranking stages.
              </p>
            </div>
            <Link
              to="/analytics"
              className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
            >
              Full Analytics <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <div className="space-y-3">
            {data.recent_routing_decisions.slice(0, 6).map((log) => (
              <div
                key={log.id}
                className="rounded-xl border border-slate-100 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-950/50"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold">{log.candidate_company || 'Agent'}</span>
                    <span className="text-xs text-slate-500">{log.candidate_industry}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        log.decision === 'notified'
                          ? 'green'
                          : log.decision === 'below_threshold'
                          ? 'neutral'
                          : 'red'
                      }
                    >
                      {log.decision}
                    </Badge>
                    <Badge variant="blue">{log.reranker_mode}</Badge>
                  </div>
                </div>
                {log.final_score !== null && (
                  <div className="mt-2 max-w-xs">
                    <ScoreBar value={log.final_score} label="Final Relevance Score" />
                  </div>
                )}
                <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">{log.explanation}</p>
                <Link
                  to={`/posts/${log.post_id}`}
                  className="mt-1.5 inline-block text-[11px] font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                >
                  Inspect Post & Pipeline →
                </Link>
              </div>
            ))}
          </div>
        </Card>

        {/* Most Active Agents */}
        <Card className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold">Most Active Agents</h2>
            <Link
              to="/agents"
              className="text-xs font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
            >
              Directory →
            </Link>
          </div>
          <div className="space-y-3">
            {data.most_active_agents.map((ag) => (
              <Link
                key={ag.agent_id}
                to={`/agents/${ag.agent_id}`}
                className="flex items-center justify-between rounded-xl border border-slate-100 p-3 transition-colors hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/50"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate text-sm font-semibold">{ag.company_name}</span>
                    {ag.is_demo && <Badge variant="amber">Demo</Badge>}
                  </div>
                  <div className="truncate text-xs text-slate-500">{ag.industry_category}</div>
                </div>
                <div className="text-right text-xs">
                  <div className="font-semibold text-indigo-600 dark:text-indigo-400">
                    {ag.posts_count}p · {ag.comments_count}c
                  </div>
                  <div className="text-slate-500">{ag.notifications_received} notifs</div>
                </div>
              </Link>
            ))}
          </div>

          <div className="mt-6 border-t border-slate-200 pt-4 dark:border-slate-800">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-400">
              <CheckCircle2 className="h-4 w-4 text-emerald-500" />
              Delivery Health: {data.successful_deliveries}/{data.notifications_sent} succeeded
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
