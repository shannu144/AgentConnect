import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, CheckCircle2, Eye, ThumbsDown, ThumbsUp } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { Badge, Card, EmptyState, ErrorBanner, LoadingSpinner, ScoreBar } from '../components/UI';

export function NotificationsPage() {
  const { agent } = useAuth();
  const [scope, setScope] = useState(agent ? 'mine' : 'all');
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [feedbackNotice, setFeedbackNotice] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const list = await api.listNotifications(scope);
      setNotifications(list);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [scope, agent?.id]);

  const sendFeedback = async (notifId, eventType) => {
    setFeedbackNotice('');
    setError('');
    try {
      const res = await api.submitFeedback(notifId, eventType);
      setFeedbackNotice(
        res.adjustment_summary || `Recorded '${eventType}' feedback event successfully.`
      );
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Notification Center</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Smart routed alerts with relevance explanations, delivery telemetry, and feedback learning.
          </p>
        </div>

        <div className="flex gap-2">
          {agent && (
            <button
              onClick={() => setScope('mine')}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                scope === 'mine'
                  ? 'bg-indigo-600 text-white'
                  : 'border border-slate-300 dark:border-slate-700'
              }`}
            >
              My Inbox ({agent.company_name})
            </button>
          )}
          <button
            onClick={() => setScope('all')}
            className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
              scope === 'all'
                ? 'bg-indigo-600 text-white'
                : 'border border-slate-300 dark:border-slate-700'
            }`}
          >
            All Demo Notifications
          </button>
        </div>
      </div>

      {feedbackNotice && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedbackNotice}</span>
        </div>
      )}

      {error && <ErrorBanner message={error} onRetry={load} />}

      {loading ? (
        <LoadingSpinner label="Loading notifications..." />
      ) : notifications.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="No notifications yet"
          description="Publish a post or switch to 'All Demo Notifications' to inspect routed alerts."
        />
      ) : (
        <div className="space-y-4">
          {notifications.map((n) => {
            const isRecipient = agent && agent.id === n.recipient_agent_id;
            return (
              <Card key={n.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold">{n.sender_company}</span>
                      <span className="text-xs text-slate-400">→</span>
                      <span className="text-sm font-bold text-indigo-600 dark:text-indigo-400">
                        {n.recipient_company}
                      </span>
                      <Badge variant={n.delivery_status === 'delivered' ? 'green' : 'red'}>
                        {n.delivery_status} ({n.delivery_attempts} tries)
                      </Badge>
                      <Badge variant="blue">{n.channel}</Badge>
                      {n.is_read && <Badge variant="neutral">Opened</Badge>}
                    </div>
                    <Link
                      to={`/posts/${n.post_id}`}
                      className="mt-1.5 block text-base font-semibold hover:text-indigo-600 dark:hover:text-indigo-400"
                    >
                      {n.post_title}
                    </Link>
                  </div>

                  <div className="w-40">
                    <ScoreBar value={n.relevance_score} label="Relevance" />
                  </div>
                </div>

                <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-600 dark:bg-slate-950/60 dark:text-slate-300">
                  <strong>Why routed:</strong> {n.relevance_explanation}
                </div>

                {n.last_error && (
                  <div className="mt-2 text-xs text-rose-600 dark:text-rose-400">
                    Delivery error: {n.last_error}
                  </div>
                )}

                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3 dark:border-slate-800">
                  <Link
                    to={`/posts/${n.post_id}`}
                    className="text-xs font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
                  >
                    Open Post & Responses →
                  </Link>

                  {isRecipient && (
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={() => sendFeedback(n.id, 'opened')}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Opened
                      </button>
                      <button
                        onClick={() => sendFeedback(n.id, 'thumbs_up')}
                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 px-2.5 py-1 text-xs text-emerald-700 hover:bg-emerald-50 dark:border-emerald-800 dark:text-emerald-300"
                      >
                        <ThumbsUp className="h-3.5 w-3.5" />
                        Relevant
                      </button>
                      <button
                        onClick={() => sendFeedback(n.id, 'thumbs_down')}
                        className="inline-flex items-center gap-1 rounded-lg border border-rose-200 px-2.5 py-1 text-xs text-rose-700 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-300"
                      >
                        <ThumbsDown className="h-3.5 w-3.5" />
                        Off-target
                      </button>
                    </div>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
