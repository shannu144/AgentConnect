import { createContext, useContext, useEffect, useState } from 'react';
import { api } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [agent, setAgent] = useState(() => {
    try {
      const saved = localStorage.getItem('agentconnect_agent');
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [systemInfo, setSystemInfo] = useState(null);
  const [lastCredentials, setLastCredentials] = useState(null);

  const refreshHealth = async () => {
    try {
      const info = await api.getHealth();
      setSystemInfo(info);
    } catch {
      // backend might be restarting
    }
  };

  useEffect(() => {
    refreshHealth();
  }, []);

  const setSession = (authResp) => {
    localStorage.setItem('agentconnect_token', authResp.access_token);
    localStorage.setItem('agentconnect_agent', JSON.stringify(authResp.agent));
    setAgent(authResp.agent);
    if (authResp.api_key || authResp.webhook_secret) {
      setLastCredentials({
        api_key: authResp.api_key,
        webhook_secret: authResp.webhook_secret,
      });
    }
  };

  const refreshAgent = async () => {
    if (!agent?.id) return;
    try {
      const fresh = await api.getAgent(agent.id);
      localStorage.setItem('agentconnect_agent', JSON.stringify(fresh));
      setAgent(fresh);
    } catch {
      // ignore
    }
  };

  const login = async (email, password) => {
    const resp = await api.loginAgent({ email, password });
    setSession(resp);
    return resp;
  };

  const register = async (payload) => {
    const resp = await api.registerAgent(payload);
    setSession(resp);
    return resp;
  };

  const demoLogin = async (agentId) => {
    const resp = await api.demoLogin(agentId);
    setSession(resp);
    return resp;
  };

  const logout = () => {
    localStorage.removeItem('agentconnect_token');
    localStorage.removeItem('agentconnect_agent');
    setAgent(null);
    setLastCredentials(null);
  };

  return (
    <AuthContext.Provider
      value={{
        agent,
        systemInfo,
        lastCredentials,
        clearLastCredentials: () => setLastCredentials(null),
        login,
        register,
        demoLogin,
        logout,
        refreshAgent,
        refreshHealth,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
