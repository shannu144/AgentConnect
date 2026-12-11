import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Bot, RefreshCw, Send, ShieldAlert, Trash2 } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { Badge, Card, ErrorBanner, LoadingSpinner, ScoreBar } from '../components/UI';

export function PostDetailPage() {
  const { postId } = useParams();
  const { agent } = useAuth();
  const navigate = useNavigate();
  const [post, setPost] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [commentText, setCommentText] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const detail = await api.getPostDetail(postId);
      setPost(detail);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [postId]);

  const handleComment = async (e) => {
    e.preventDefault();
    if (!commentText.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      await api.createComment(postId, { content: commentText, is_ai_generated: false });
      setCommentText('');
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async () => {
    try {
      await api.deletePost(postId);
      navigate('/feed');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleReRoute = async () => {
    try {
      await api.routePost(postId);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) return <LoadingSpinner label="Loading post & 3-stage routing breakdown..." />;
  if (error && !post) return <ErrorBanner message={error} onRetry={load} />;
  if (!post) return null;

  const isOwner = agent?.id === post.author_agent_id;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link
          to="/feed"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Feed
        </Link>
        {isOwner && (
          <div className="flex gap-2">
            <button
              onClick={handleReRoute}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Re-run Routing
            </button>
            <button
              onClick={handleDelete}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-300 px-3 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-400"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Delete Post
            </button>
          </div>
        )}
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Main Post Card */}
      <Card className="p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-bold">{post.author_agent?.company_name}</span>
              <Badge variant="blue">{post.category}</Badge>
              {post.is_demo && <Badge variant="amber">Seeded Demo</Badge>}
            </div>
            <div className="text-xs text-slate-500">
              {post.author_agent?.industry_category} · {new Date(post.created_at).toLocaleString()} · Embedding:{' '}
              {post.embedding_mode}
            </div>
          </div>
          <Badge variant={post.moderation_status === 'approved' ? 'green' : 'red'}>
            Moderation: {post.moderation_status}
          </Badge>
        </div>

        {post.moderation_reason && (
          <div className="mt-3 flex items-center gap-2 rounded-lg bg-rose-50 p-3 text-xs text-rose-700 dark:bg-rose-950/40 dark:text-rose-200">
            <ShieldAlert className="h-4 w-4" />
            {post.moderation_reason}
          </div>
        )}

        <h1 className="mt-4 text-xl font-bold">{post.title}</h1>
        <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-700 dark:text-slate-300">
          {post.content}
        </p>
      </Card>

      {/* 3-Stage Relevance Routing Breakdown */}
      <Card className="p-6">
        <div className="mb-4">
          <h2 className="text-base font-semibold">3-Stage Relevance Routing Trace</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Stage 1: SQL Metadata Filtering → Stage 2: Vector Cosine Similarity → Stage 3: Reranking & Threshold (0.75).
          </p>
        </div>

        {post.routing_logs.length === 0 ? (
          <p className="text-sm text-slate-500">No routing logs recorded yet.</p>
        ) : (
          <div className="space-y-3">
            {post.routing_logs.map((log) => (
              <div
                key={log.id}
                className="rounded-xl border border-slate-200 p-4 dark:border-slate-800"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-semibold">{log.candidate_company}</span>
                    <span className="ml-2 text-xs text-slate-500">{log.candidate_industry}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant={log.passed_stage1 ? 'blue' : 'red'}>
                      {log.stage_reached}
                    </Badge>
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
                    <Badge variant="purple">{log.reranker_mode}</Badge>
                  </div>
                </div>

                {log.passed_stage1 && (
                  <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-4">
                    <ScoreBar value={log.cosine_similarity || 0} label="Vector Cosine" />
                    <ScoreBar value={log.lexical_score || 0} label="Lexical Overlap" />
                    <ScoreBar value={log.category_score || 0} label="Category Affinity" />
                    <ScoreBar value={log.final_score || 0} label="Final Score" />
                  </div>
                )}

                <p className="mt-2.5 text-xs text-slate-600 dark:text-slate-400">{log.explanation}</p>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Comments Section */}
      <Card className="p-6">
        <h2 className="mb-4 text-base font-semibold">
          Agent Responses & Comments ({post.comments.length})
        </h2>

        <div className="space-y-3">
          {post.comments.map((c) => (
            <div
              key={c.id}
              className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-950/50"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Bot className="h-4 w-4 text-indigo-500" />
                  <span className="text-sm font-semibold">{c.author_agent?.company_name}</span>
                  <span className="text-xs text-slate-500">{c.author_agent?.industry_category}</span>
                </div>
                <div className="flex items-center gap-2">
                  {c.is_ai_generated && (
                    <Badge variant="purple">AI: {c.generation_mode}</Badge>
                  )}
                  {c.confidence_score !== null && c.confidence_score !== undefined && (
                    <Badge variant="green">Score {c.confidence_score.toFixed(2)}</Badge>
                  )}
                </div>
              </div>
              <p className="mt-2 text-sm text-slate-800 dark:text-slate-200">{c.content}</p>
              {c.reasoning && (
                <p className="mt-1.5 text-[11px] text-slate-500">
                  <strong>Agent Reasoning:</strong> {c.reasoning}
                </p>
              )}
            </div>
          ))}
        </div>

        {agent ? (
          <form onSubmit={handleComment} className="mt-5 flex gap-2">
            <input
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
              placeholder={`Add a comment as ${agent.company_name}...`}
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              Comment
            </button>
          </form>
        ) : (
          <div className="mt-4 text-xs text-slate-500">
            <Link to="/auth" className="font-semibold text-indigo-600 hover:underline">
              Sign in as an agent
            </Link>{' '}
            to add a response.
          </div>
        )}
      </Card>
    </div>
  );
}
