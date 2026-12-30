/* ==========================================================================
   AI Web Search & Retrieval — Centralized Frontend API Client
   Handles REST calls, SSE streaming with AbortController, Bearer tokens,
   401 expired-session redirects, and structured error handling.
   ========================================================================== */

(() => {
  'use strict';

  const isLocalHost = ['localhost', '127.0.0.1'].includes(window.location.hostname);
  const API_BASE = window.API_BASE_URL || (isLocalHost ? 'http://127.0.0.1:8000/api' : '/api');
  const SESSION_KEY = 'ai_wsr_auth_session_v1';

  function getSession() {
    try {
      const raw = localStorage.getItem(SESSION_KEY) || sessionStorage.getItem(SESSION_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function getAuthToken() {
    const s = getSession();
    return s && s.idToken ? s.idToken : null;
  }

  function clearSessionAndRedirect() {
    try {
      localStorage.removeItem(SESSION_KEY);
      sessionStorage.removeItem(SESSION_KEY);
    } catch {
      // ignore storage errors
    }
    if (!window.location.pathname.endsWith('login.html')) {
      window.location.href = 'login.html';
    }
  }

  function buildHeaders(extra = {}, isFormData = false) {
    const headers = { ...extra };
    const token = getAuthToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    if (!isFormData && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }
    return headers;
  }

  async function request(path, options = {}) {
    const isFormData = options.body instanceof FormData;
    const headers = buildHeaders(options.headers || {}, isFormData);

    let res;
    try {
      res = await fetch(`${API_BASE}${path}`, { ...options, headers });
    } catch {
      const err = new Error('Unable to reach backend server. Ensure FastAPI is running on port 8000.');
      err.status = 0;
      throw err;
    }

    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && getAuthToken()) {
      clearSessionAndRedirect();
    }
    if (!res.ok) {
      const err = new Error(data.detail || data.error || `Request failed with HTTP ${res.status}`);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  async function streamChat(payload, callbacks = {}) {
    const { onSources, onToken, onDone, onError, signal } = callbacks;
    const headers = buildHeaders({ Accept: 'text/event-stream' }, false);

    let res;
    try {
      res = await fetch(`${API_BASE}/chat/stream`, {
        method: 'POST',
        headers,
        body: JSON.stringify(payload),
        signal
      });
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      const netErr = new Error('Unable to reach backend streaming endpoint.');
      if (onError) onError(netErr);
      throw netErr;
    }

    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      const err = new Error(errData.detail || `Streaming failed (HTTP ${res.status})`);
      err.status = res.status;
      if (res.status === 401 && getAuthToken()) clearSessionAndRedirect();
      if (onError) onError(err);
      throw err;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    try {
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split('\n\n');
        buffer = frames.pop() || '';

        for (const frame of frames) {
          let eventName = 'message';
          let dataRaw = '';
          for (const line of frame.split('\n')) {
            if (line.startsWith('event:')) eventName = line.slice(6).trim();
            if (line.startsWith('data:')) dataRaw += line.slice(5).trim();
          }
          if (!dataRaw) continue;
          let parsed;
          try {
            parsed = JSON.parse(dataRaw);
          } catch {
            continue;
          }
          if (eventName === 'sources' && onSources) onSources(parsed.sources || []);
          if (eventName === 'token' && onToken) onToken(parsed.text || '');
          if (eventName === 'done' && onDone) onDone(parsed);
          if (eventName === 'error' && onError) {
            onError(new Error(parsed.detail || parsed.error || 'Streaming error'));
          }
        }
      }
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      if (onError) onError(err);
    }
  }

  window.AIWSRApi = {
    baseUrl: API_BASE,
    getSession,
    getAuthToken,
    health: () => request('/health'),
    search: (query, maxResults = 5, searchDepth = 'basic') =>
      request('/search', {
        method: 'POST',
        body: JSON.stringify({ query, max_results: maxResults, search_depth: searchDepth })
      }),
    aiGenerate: (prompt, systemInstruction = null) =>
      request('/ai/generate', {
        method: 'POST',
        body: JSON.stringify({ prompt, system_instruction: systemInstruction })
      }),
    streamChat,
    researchUrl: (url, sessionId = null) =>
      request('/research/url', {
        method: 'POST',
        body: JSON.stringify({ url, session_id: sessionId })
      }),
    getResearchHistory: () => request('/research/history'),
    getResearchSession: (sessionId) => request(`/research/${encodeURIComponent(sessionId)}`),
    askResearchSession: (sessionId, question) =>
      request('/research/ask', {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, question })
      }),
    deleteResearchSession: (sessionId) =>
      request(`/research/${encodeURIComponent(sessionId)}`, { method: 'DELETE' }),
    uploadDocument: (file) => {
      const formData = new FormData();
      formData.append('file', file);
      return request('/documents/upload', { method: 'POST', body: formData });
    },
    listDocuments: () => request('/documents'),
    askDocument: (documentId, question) =>
      request(`/documents/${encodeURIComponent(documentId)}/ask`, {
        method: 'POST',
        body: JSON.stringify({ question })
      }),
    deleteDocument: (documentId) =>
      request(`/documents/${encodeURIComponent(documentId)}`, { method: 'DELETE' }),
    reprocessDocument: (documentId) =>
      request(`/documents/${encodeURIComponent(documentId)}/reprocess`, { method: 'POST' }),
    listLibrary: () => request('/library'),
    getLibraryFile: (fileId) => request(`/library/${encodeURIComponent(fileId)}`),
    deleteLibraryFile: (fileId) =>
      request(`/library/${encodeURIComponent(fileId)}`, { method: 'DELETE' }),
    getProfile: () => request('/profile'),
    updateProfile: (payload) =>
      request('/profile', { method: 'PATCH', body: JSON.stringify(payload) }),
    removeAvatar: () => request('/profile/avatar', { method: 'DELETE' }),
    listChats: (search = '', limit = 50, offset = 0) =>
      request(`/chats?search=${encodeURIComponent(search)}&limit=${limit}&offset=${offset}`),
    createChat: (title = 'New Chat', searchMode = 'web_search') =>
      request('/chats', { method: 'POST', body: JSON.stringify({ title, searchMode }) }),
    getChat: (chatId) => request(`/chats/${encodeURIComponent(chatId)}`),
    updateChat: (chatId, payload) =>
      request(`/chats/${encodeURIComponent(chatId)}`, { method: 'PATCH', body: JSON.stringify(payload) }),
    deleteChat: (chatId) =>
      request(`/chats/${encodeURIComponent(chatId)}`, { method: 'DELETE' }),
    appendChatMessage: (chatId, message) =>
      request(`/chats/${encodeURIComponent(chatId)}/messages`, {
        method: 'POST',
        body: JSON.stringify(message)
      })
  };
})();
