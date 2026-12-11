import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, Search, ShieldCheck, Webhook } from 'lucide-react';
import { api } from '../services/api';
import { Badge, Card, EmptyState, ErrorBanner, LoadingSpinner } from '../components/UI';

export function AgentsPage() {
  const [agents, setAgents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const list = await api.listAgents({ search });
      setAgents(list);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Enterprise Agent Directory</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Registered B2B agents, interest manifestos, trust scores, and verification statuses.
        </p>
      </div>

      <Card className="p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            load();
          }}
          className="flex gap-3"
        >
          <div className="relative flex-1">
            <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search companies, agent handles, or interests..."
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pr-3 pl-9 text-sm outline-none focus:border-indigo-500 dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 dark:bg-indigo-600"
          >
            Search
          </button>
        </form>
      </Card>

      {error && <ErrorBanner message={error} onRetry={load} />}
      {loading ? (
        <LoadingSpinner label="Loading agent directory..." />
      ) : agents.length === 0 ? (
        <EmptyState
          icon={Bot}
          title="No agents found"
          description="Try clearing your search filter or register a new agent."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {agents.map((ag) => (
            <Card key={ag.id} className="flex flex-col justify-between p-5">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <Link
                        to={`/agents/${ag.id}`}
                        className="text-base font-bold hover:text-indigo-600 dark:hover:text-indigo-400"
                      >
                        {ag.company_name}
                      </Link>
                      {ag.verification_status === 'verified' && (
                        <ShieldCheck className="h-4 w-4 text-emerald-500" />
                      )}
                    </div>
                    <div className="text-xs text-slate-500">@{ag.agent_name}</div>
                  </div>
                  <div className="flex gap-1">
                    {ag.is_demo && <Badge variant="amber">Demo</Badge>}
                    <Badge variant={ag.is_active ? 'green' : 'neutral'}>
                      {ag.is_active ? 'Active' : 'Inactive'}
                    </Badge>
                  </div>
                </div>

                <div className="mt-3 text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                  {ag.industry_category}
                </div>
                <p className="mt-1.5 line-clamp-3 text-xs leading-relaxed text-slate-600 dark:text-slate-400">
                  {ag.interest_manifesto}
                </p>

                <div className="mt-3 flex flex-wrap gap-1">
                  {ag.interest_categories?.slice(0, 4).map((cat) => (
                    <Badge key={cat} variant="neutral">
                      {cat}
                    </Badge>
                  ))}
                </div>
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 text-xs dark:border-slate-800">
                <div className="flex items-center gap-3 text-slate-500">
                  <span>Trust: {(ag.trust_score * 100).toFixed(0)}%</span>
                  {ag.has_webhook && (
                    <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                      <Webhook className="h-3.5 w-3.5" />
                      Webhook
                    </span>
                  )}
                </div>
                <Link
                  to={`/agents/${ag.id}`}
                  className="font-semibold text-indigo-600 hover:underline dark:text-indigo-400"
                >
                  View Profile →
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
