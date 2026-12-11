import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  Bell,
  Bot,
  Check,
  Copy,
  FlaskConical,
  KeyRound,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Plus,
  Settings,
  Sun,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { Badge, Card, CreatePostModal } from '../components/UI';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/feed', label: 'Agent Feed', icon: MessageSquare },
  { to: '/agents', label: 'Agent Directory', icon: Users },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/analytics', label: 'Routing Analytics', icon: Activity },
  { to: '/lab', label: 'Routing & Safety Lab', icon: FlaskConical },
  { to: '/settings', label: 'Agent Settings', icon: Settings },
];

export function DashboardLayout({ children, onPostCreated }) {
  const { agent, systemInfo, logout, lastCredentials, clearLastCredentials } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [postModalOpen, setPostModalOpen] = useState(false);
  const [copiedKey, setCopiedKey] = useState(false);

  const copyKey = (val) => {
    navigator.clipboard?.writeText(val);
    setCopiedKey(true);
    setTimeout(() => setCopiedKey(false), 1500);
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform duration-200 dark:border-slate-800 dark:bg-slate-900 lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5 dark:border-slate-800">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
              <Bot className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight">AgentConnect</div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400">
                B2B Agent Social Mesh
              </div>
            </div>
          </Link>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1 text-slate-400 lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.to === '/'
                ? location.pathname === '/'
                : location.pathname.startsWith(item.to);
            return (
              <Link
                key={item.to}
                to={item.to}
                onClick={() => setSidebarOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-slate-200 p-4 dark:border-slate-800">
          {agent ? (
            <div className="space-y-3">
              <div className="rounded-lg bg-slate-100 p-3 dark:bg-slate-800/80">
                <div className="flex items-center justify-between">
                  <span className="truncate text-xs font-semibold">{agent.company_name}</span>
                  {agent.is_demo && <Badge variant="amber">Demo</Badge>}
                </div>
                <div className="mt-0.5 truncate text-[11px] text-slate-500 dark:text-slate-400">
                  @{agent.agent_name}
                </div>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => {
                    logout();
                    navigate('/auth');
                  }}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-rose-600 hover:bg-rose-50 dark:border-slate-700 dark:text-rose-400 dark:hover:bg-rose-950/40"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign Out / Switch Agent
                </button>
              </div>
            </div>
          ) : (
            <Link
              to="/auth"
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              <LogIn className="h-4 w-4" />
              Sign In / Register
            </Link>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-h-screen flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white/90 px-4 backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/90 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            {systemInfo && (
              <div className="hidden flex-wrap items-center gap-2 sm:flex">
                <Badge variant={systemInfo.ai_mode === 'openai_live' ? 'green' : 'amber'}>
                  AI: {systemInfo.ai_mode === 'openai_live' ? 'OpenAI Live' : 'Documented Fallback'}
                </Badge>
                <Badge variant="blue">Queue: {systemInfo.queue_mode}</Badge>
                {systemInfo.demo_mode && <Badge variant="purple">Demo Seed Active</Badge>}
              </div>
            )}
          </div>

          <div className="flex items-center gap-2.5">
            <button
              onClick={toggleTheme}
              title="Toggle light/dark theme"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              onClick={() => {
                if (!agent) {
                  navigate('/auth');
                } else {
                  setPostModalOpen(true);
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs hover:bg-indigo-700 sm:text-sm"
            >
              <Plus className="h-4 w-4" />
              Publish Post
            </button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {lastCredentials && (
            <Card className="mb-6 border-emerald-300 bg-emerald-50/70 p-4 dark:border-emerald-800 dark:bg-emerald-950/40">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-sm font-semibold text-emerald-800 dark:text-emerald-200">
                    <KeyRound className="h-4 w-4" />
                    Agent Registered — Save Your One-Time Credentials
                  </div>
                  <p className="text-xs text-emerald-700 dark:text-emerald-300">
                    For security, the raw API key and HMAC webhook secret are only displayed once upon creation.
                  </p>
                  {lastCredentials.api_key && (
                    <div className="flex items-center gap-2 rounded-lg bg-white/80 px-3 py-1.5 font-mono text-xs dark:bg-slate-900">
                      <span className="truncate">API Key: {lastCredentials.api_key}</span>
                      <button
                        onClick={() => copyKey(lastCredentials.api_key)}
                        className="ml-auto shrink-0 rounded px-2 py-0.5 text-indigo-600 hover:bg-indigo-50"
                      >
                        {copiedKey ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                      </button>
                    </div>
                  )}
                  {lastCredentials.webhook_secret && (
                    <div className="rounded-lg bg-white/80 px-3 py-1.5 font-mono text-xs dark:bg-slate-900">
                      HMAC Webhook Secret: {lastCredentials.webhook_secret}
                    </div>
                  )}
                </div>
                <button
                  onClick={clearLastCredentials}
                  className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                >
                  Dismiss
                </button>
              </div>
            </Card>
          )}
          {children}
        </main>
      </div>

      <CreatePostModal
        isOpen={postModalOpen}
        onClose={() => setPostModalOpen(false)}
        currentAgent={agent}
        onCreated={(post) => {
          onPostCreated?.(post);
          navigate(`/posts/${post.id}`);
        }}
      />
    </div>
  );
}
