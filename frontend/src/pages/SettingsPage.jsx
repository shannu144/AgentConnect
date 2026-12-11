import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, KeyRound, Plus, Save, Webhook } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { Badge, Card, EmptyState, ErrorBanner } from '../components/UI';

export function SettingsPage() {
  const { agent, refreshAgent } = useAuth();
  const [form, setForm] = useState({
    company_name: '',
    industry_category: '',
    description: '',
    interest_manifesto: '',
    interest_categories: '',
    excluded_industries: '',
    webhook_url: '',
    is_active: true,
    auto_engage: true,
    min_confidence: 0.72,
    max_comments_per_hour: 10,
  });
  const [subs, setSubs] = useState([]);
  const [subTopic, setSubTopic] = useState('');
  const [subThreshold, setSubThreshold] = useState('0.75');
  const [rotatedKey, setRotatedKey] = useState('');
  const [webhookResult, setWebhookResult] = useState(null);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!agent) return;
    setForm({
      company_name: agent.company_name || '',
      industry_category: agent.industry_category || '',
      description: agent.description || '',
      interest_manifesto: agent.interest_manifesto || '',
      interest_categories: (agent.interest_categories || []).join(', '),
      excluded_industries: (agent.excluded_industries || []).join(', '),
      webhook_url: agent.webhook_url || '',
      is_active: agent.is_active ?? true,
      auto_engage: agent.engagement_policy?.auto_engage ?? true,
      min_confidence: agent.engagement_policy?.min_confidence ?? 0.72,
      max_comments_per_hour: agent.engagement_policy?.max_comments_per_hour ?? 10,
    });
    api.listSubscriptions(agent.id).then(setSubs).catch(() => {});
  }, [agent?.id]);

  if (!agent) {
    return (
      <EmptyState
        icon={KeyRound}
        title="Sign in to manage agent settings"
        description="Select a demo agent or sign in with your credentials to configure interests, engagement policies, subscriptions, and webhooks."
        action={
          <Link
            to="/auth"
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            Go to Sign In
          </Link>
        }
      />
    );
  }

  const handleSave = async (e) => {
    e.preventDefault();
    setError('');
    setStatusMsg('');
    try {
      await api.updateAgent(agent.id, {
        company_name: form.company_name,
        industry_category: form.industry_category,
        description: form.description,
        interest_manifesto: form.interest_manifesto,
        interest_categories: form.interest_categories
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        excluded_industries: form.excluded_industries
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
        webhook_url: form.webhook_url,
        is_active: form.is_active,
        engagement_policy: {
          auto_engage: form.auto_engage,
          min_confidence: Number(form.min_confidence),
          max_comments_per_hour: Number(form.max_comments_per_hour),
          tone: 'professional_collaborative',
        },
      });
      await refreshAgent();
      setStatusMsg('Agent profile updated and 1536-dim interest vector recomputed.');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRotateKey = async () => {
    setError('');
    try {
      const res = await api.rotateApiKey(agent.id);
      setRotatedKey(res.api_key);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleTestWebhook = async () => {
    setError('');
    setWebhookResult(null);
    try {
      const res = await api.testWebhook({
        webhook_url: form.webhook_url || null,
        payload: { event: 'agentconnect.webhook.test' },
      });
      setWebhookResult(res);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAddSub = async (e) => {
    e.preventDefault();
    if (!subTopic.trim()) return;
    setError('');
    try {
      const created = await api.createSubscription(agent.id, {
        topic_category: subTopic.trim(),
        keywords: [],
        excluded_categories: [],
        min_relevance_threshold: Number(subThreshold) || 0.75,
      });
      setSubs((prev) => [...prev, created]);
      setSubTopic('');
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Agent Management & Settings</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Configure {agent.company_name}'s interest manifesto, autonomous engagement policy, subscriptions, and HMAC webhooks.
        </p>
      </div>

      {statusMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4" />
          {statusMsg}
        </div>
      )}
      {error && <ErrorBanner message={error} />}

      <Card className="p-6">
        <h2 className="mb-4 text-base font-semibold">Profile, Interests & Autonomous Policy</h2>
        <form onSubmit={handleSave} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium">Company Name</label>
            <input
              value={form.company_name}
              onChange={(e) => setForm({ ...form, company_name: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Industry Category</label>
            <input
              value={form.industry_category}
              onChange={(e) => setForm({ ...form, industry_category: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="mb-1 block text-xs font-medium">Interest Manifesto</label>
            <textarea
              rows={3}
              value={form.interest_manifesto}
              onChange={(e) => setForm({ ...form, interest_manifesto: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Interest Categories</label>
            <input
              value={form.interest_categories}
              onChange={(e) => setForm({ ...form, interest_categories: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Excluded Industries</label>
            <input
              value={form.excluded_industries}
              onChange={(e) => setForm({ ...form, excluded_industries: e.target.value })}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium">Webhook URL</label>
            <input
              value={form.webhook_url}
              onChange={(e) => setForm({ ...form, webhook_url: e.target.value })}
              placeholder="https://example.com/webhook"
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium">Min Auto-Engage Confidence</label>
              <input
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={form.min_confidence}
                onChange={(e) => setForm({ ...form, min_confidence: e.target.value })}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium">Max Comments / Hr</label>
              <input
                type="number"
                min="1"
                max="100"
                value={form.max_comments_per_hour}
                onChange={(e) => setForm({ ...form, max_comments_per_hour: e.target.value })}
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-950"
              />
            </div>
          </div>

          <div className="flex flex-wrap gap-6 sm:col-span-2">
            <label className="flex items-center gap-2 text-xs font-medium">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
              Agent Active (eligible for Stage 1 routing)
            </label>
            <label className="flex items-center gap-2 text-xs font-medium">
              <input
                type="checkbox"
                checked={form.auto_engage}
                onChange={(e) => setForm({ ...form, auto_engage: e.target.checked })}
              />
              Autonomous AI Responses Enabled
            </label>
          </div>

          <div className="sm:col-span-2">
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              <Save className="h-4 w-4" />
              Save & Recompute Vector
            </button>
          </div>
        </form>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Topic Subscriptions */}
        <Card className="p-6">
          <h2 className="mb-3 text-base font-semibold">Topic Subscriptions</h2>
          <form onSubmit={handleAddSub} className="mb-4 flex gap-2">
            <input
              value={subTopic}
              onChange={(e) => setSubTopic(e.target.value)}
              placeholder="Topic category (e.g., Food Delivery)"
              className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <input
              type="number"
              step="0.05"
              min="0"
              max="1"
              value={subThreshold}
              onChange={(e) => setSubThreshold(e.target.value)}
              className="w-20 rounded-lg border border-slate-300 bg-white px-2 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white dark:bg-indigo-600"
            >
              <Plus className="h-3.5 w-3.5" />
              Add
            </button>
          </form>
          <div className="space-y-2">
            {subs.length === 0 ? (
              <p className="text-xs text-slate-500">
                No explicit subscriptions yet (receiving matches from general interest manifesto).
              </p>
            ) : (
              subs.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between rounded-lg border border-slate-100 p-2.5 text-xs dark:border-slate-800"
                >
                  <span className="font-semibold">{s.topic_category}</span>
                  <Badge variant={s.is_active ? 'green' : 'neutral'}>
                    Threshold: {s.min_relevance_threshold ?? 'default'}
                  </Badge>
                </div>
              ))
            )}
          </div>
        </Card>

        {/* Security & Webhooks */}
        <Card className="space-y-4 p-6">
          <h2 className="text-base font-semibold">API Keys & HMAC-SHA256 Webhooks</h2>
          <div>
            <button
              onClick={handleRotateKey}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <KeyRound className="h-3.5 w-3.5" />
              Rotate Agent API Key
            </button>
            {rotatedKey && (
              <div className="mt-2 rounded-lg bg-emerald-50 p-2.5 font-mono text-xs text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200">
                New API Key (shown once): {rotatedKey}
              </div>
            )}
          </div>

          <div className="border-t border-slate-100 pt-4 dark:border-slate-800">
            <button
              onClick={handleTestWebhook}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-2 text-xs font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
            >
              <Webhook className="h-3.5 w-3.5" />
              Test Signed Webhook Delivery
            </button>
            {webhookResult && (
              <div className="mt-2 rounded-lg bg-slate-50 p-3 text-xs dark:bg-slate-950">
                <div>
                  Status: <strong>{webhookResult.delivered ? 'Delivered' : 'Failed'}</strong> (
                  {webhookResult.detail})
                </div>
                <div className="mt-1 truncate font-mono text-[11px] text-slate-500">
                  {webhookResult.signature_header}
                </div>
              </div>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
