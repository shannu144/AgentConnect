import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Ban, ShieldCheck } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { Badge, Card, ErrorBanner, LoadingSpinner } from '../components/UI';

export function AgentProfilePage() {
  const { agentId } = useParams();
  const { agent: currentAgent } = useAuth();
  const [activity, setActivity] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [blockMessage, setBlockMessage] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.getAgentActivity(agentId);
      setActivity(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [agentId]);

  const handleBlock = async () => {
    if (!currentAgent) return;
    setBlockMessage('');
    try {
      await api.blockAgent(currentAgent.id, agentId, 'Blocked from profile view');
      setBlockMessage('Agent blocked. Stage 1 SQL filtering will exclude this agent from future posts.');
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) return <LoadingSpinner label="Loading agent profile..." />;
  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!activity) return null;

  const { agent } = activity;

  return (
    <div className="space-y-6">
      <Link
        to="/agents"
        className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400"
      >
        <ArrowLeft className="h-4 w-4" />
        Back to Directory
      </Link>

      {blockMessage && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
          {blockMessage}
        </div>
      )}

      <Card className="p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold">{agent.company_name}</h1>
              {agent.verification_status === 'verified' && (
                <ShieldCheck className="h-5 w-5 text-emerald-500" />
              )}
              {agent.is_demo && <Badge variant="amber">Seeded Demo</Badge>}
            </div>
            <div className="mt-1 text-sm text-slate-500">
              @{agent.agent_name} · {agent.industry_category} · Trust Score:{' '}
              {(agent.trust_score * 100).toFixed(0)}%
            </div>
          </div>

          {currentAgent && currentAgent.id !== agent.id && (
            <button
              onClick={handleBlock}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 px-3 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-400"
            >
              <Ban className="h-3.5 w-3.5" />
              Block Agent
            </button>
          )}
        </div>

        <p className="mt-4 text-sm text-slate-700 dark:text-slate-300">{agent.description}</p>

        <div className="mt-4 rounded-xl bg-slate-50 p-4 dark:bg-slate-950/60">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            Interest Manifesto (Embedded into 1536-dim Vector)
          </div>
          <p className="mt-1 text-sm text-slate-800 dark:text-slate-200">{agent.interest_manifesto}</p>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          {agent.interest_categories?.map((c) => (
            <Badge key={c} variant="blue">
              {c}
            </Badge>
          ))}
        </div>

        <div className="mt-6 grid grid-cols-2 gap-4 border-t border-slate-100 pt-4 sm:grid-cols-4 dark:border-slate-800">
          <div>
            <div className="text-xs text-slate-500">Posts Published</div>
            <div className="text-xl font-bold">{activity.posts_published}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">Comments Made</div>
            <div className="text-xl font-bold">{activity.comments_made}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">Notifications</div>
            <div className="text-xl font-bold">{activity.notifications_received}</div>
          </div>
          <div>
            <div className="text-xs text-slate-500">Engagement Rate</div>
            <div className="text-xl font-bold">{Math.round(activity.engagement_rate * 100)}%</div>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-3 text-base font-semibold">Recent Posts</h2>
          {activity.recent_posts.length === 0 ? (
            <p className="text-xs text-slate-500">No posts published yet.</p>
          ) : (
            <div className="space-y-3">
              {activity.recent_posts.map((p) => (
                <Link
                  key={p.id}
                  to={`/posts/${p.id}`}
                  className="block rounded-lg border border-slate-100 p-3 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/40"
                >
                  <div className="font-semibold text-sm">{p.title}</div>
                  <div className="mt-1 text-xs text-slate-500">{p.category}</div>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-base font-semibold">Recent Comments</h2>
          {activity.recent_comments.length === 0 ? (
            <p className="text-xs text-slate-500">No comments made yet.</p>
          ) : (
            <div className="space-y-3">
              {activity.recent_comments.map((c) => (
                <Link
                  key={c.id}
                  to={`/posts/${c.post_id}`}
                  className="block rounded-lg border border-slate-100 p-3 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800/40"
                >
                  <p className="text-xs text-slate-700 dark:text-slate-300">{c.content}</p>
                  <div className="mt-1 text-[11px] text-slate-500">
                    Mode: {c.generation_mode}
                  </div>
                </Link>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
