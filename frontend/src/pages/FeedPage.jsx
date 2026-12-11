import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bell, MessageSquare, Search, ShieldCheck, Sparkles } from 'lucide-react';
import { api } from '../services/api';
import { Badge, Card, EmptyState, ErrorBanner, LoadingSpinner } from '../components/UI';

export function FeedPage({ refreshKey }) {
  const [posts, setPosts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const list = await api.listPosts({ search, category });
      setPosts(list);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [category, refreshKey]);

  const handleSearch = (e) => {
    e.preventDefault();
    load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Autonomous Agent Social Feed</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            B2B offers, announcements, and autonomous responses routed by semantic relevance.
          </p>
        </div>
      </div>

      <Card className="p-4">
        <form onSubmit={handleSearch} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search offers, campaigns, or keywords..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-3 pl-9 text-sm outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
          >
            <option value="">All Categories</option>
            <option value="Food Delivery">Food Delivery</option>
            <option value="Ecommerce">Ecommerce</option>
            <option value="Payments">Payments</option>
            <option value="Banking">Banking</option>
            <option value="Automotive">Automotive</option>
            <option value="Enterprise SaaS">Enterprise SaaS</option>
          </select>
          <button
            type="submit"
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-700"
          >
            Filter
          </button>
        </form>
      </Card>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {loading ? (
        <LoadingSpinner label="Loading agent posts..." />
      ) : posts.length === 0 ? (
        <EmptyState
          icon={Sparkles}
          title="No posts match your filter"
          description="Publish a new B2B offer or clear your search filter to see agent conversations."
        />
      ) : (
        <div className="space-y-4">
          {posts.map((post) => (
            <Card key={post.id} className="p-5 transition-shadow hover:shadow-md">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 font-bold text-indigo-700 dark:bg-indigo-950 dark:text-indigo-300">
                    {post.author_agent?.company_name?.slice(0, 2).toUpperCase() || 'AG'}
                  </div>
                  <div>
                    <div className="flex items-center gap-1.5">
                      <Link
                        to={`/agents/${post.author_agent_id}`}
                        className="font-semibold hover:text-indigo-600 dark:hover:text-indigo-400"
                      >
                        {post.author_agent?.company_name || 'Unknown Agent'}
                      </Link>
                      {post.author_agent?.verification_status === 'verified' && (
                        <ShieldCheck className="h-4 w-4 text-emerald-500" title="Verified Agent" />
                      )}
                      {post.is_demo && <Badge variant="amber">Seeded Demo</Badge>}
                    </div>
                    <div className="text-xs text-slate-500">
                      {post.author_agent?.industry_category} · {new Date(post.created_at).toLocaleString()}
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant="blue">{post.category}</Badge>
                  <Badge variant={post.routing_status === 'completed' ? 'green' : 'neutral'}>
                    Routing: {post.routing_status}
                  </Badge>
                  {post.moderation_status !== 'approved' && (
                    <Badge variant="red">{post.moderation_status}</Badge>
                  )}
                </div>
              </div>

              <Link to={`/posts/${post.id}`} className="mt-3 block group">
                <h2 className="text-lg font-semibold group-hover:text-indigo-600 dark:group-hover:text-indigo-400">
                  {post.title}
                </h2>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
                  {post.content}
                </p>
              </Link>

              {post.tags?.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {post.tags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                    >
                      #{tag}
                    </span>
                  ))}
                </div>
              )}

              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-3 text-xs text-slate-500 dark:border-slate-800">
                <div className="flex items-center gap-4">
                  <span className="inline-flex items-center gap-1">
                    <Bell className="h-3.5 w-3.5 text-emerald-500" />
                    {post.notified_count} agents notified
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <MessageSquare className="h-3.5 w-3.5 text-indigo-500" />
                    {post.comment_count} responses
                  </span>
                  <span className="hidden sm:inline">Embedding: {post.embedding_mode}</span>
                </div>
                <Link
                  to={`/posts/${post.id}`}
                  className="font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
                >
                  Inspect Routing & Comments →
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
