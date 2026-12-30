/* ==========================================================================
   AI Web Search & Retrieval — Interactive Frontend Logic
   ========================================================================== */

(() => {
  'use strict';

  const STORAGE_KEYS = {
    chats: 'ai_wsr_chats_v2',
    library: 'ai_wsr_library_v2'
  };

  // Start clean with zero mock/sample data — populated strictly by real user actions
  const DEFAULT_DOCS = [];
  const DEFAULT_LIBRARY = [];
  const DEFAULT_CHATS = [];

  // App State
  const state = {
    activeView: 'chat',
    searchMode: 'Web Search',
    currentChatId: null,
    chats: loadJSON(STORAGE_KEYS.chats, DEFAULT_CHATS),
    library: loadJSON(STORAGE_KEYS.library, DEFAULT_LIBRARY),
    attachments: [],
    selectedLibraryIds: new Set(),
    docsCategory: 'All',
    libraryType: 'All',
    isGenerating: false
  };

  // Helpers
  function loadJSON(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      if (!raw) return fallback;
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : fallback;
    } catch {
      return fallback;
    }
  }

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEYS.chats, JSON.stringify(state.chats));
      localStorage.setItem(STORAGE_KEYS.library, JSON.stringify(state.library));
    } catch {
      // Ignore storage quota errors in restricted environments
    }
  }

  function escapeHTML(str) {
    const div = document.createElement('div');
    div.textContent = str ?? '';
    return div.innerHTML;
  }

  function nowTime() {
    return new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  }

  function showToast(message) {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(8px)';
      toast.style.transition = 'all 0.2s ease';
      setTimeout(() => toast.remove(), 220);
    }, 2600);
  }

  // DOM References
  const sidebar = document.getElementById('sidebar');
  const sidebarBackdrop = document.getElementById('sidebarBackdrop');
  const navItems = document.querySelectorAll('.nav-item');
  const views = document.querySelectorAll('.view');
  const heroBanner = document.getElementById('heroBanner');
  const quickCards = document.getElementById('quickCards');
  const chatThreadHeader = document.getElementById('chatThreadHeader');
  const chatThreadTitle = document.getElementById('chatThreadTitle');
  const chatModeBadge = document.getElementById('chatModeBadge');
  const chatMessages = document.getElementById('chatMessages');
  const chatEmpty = document.getElementById('chatEmpty');
  const chatInput = document.getElementById('chatInput');
  const attachmentPreviews = document.getElementById('attachmentPreviews');
  const modeBtn = document.getElementById('modeBtn');
  const modeBtnLabel = document.getElementById('modeBtnLabel');
  const modeMenu = document.getElementById('modeMenu');
  const accountBtn = document.getElementById('accountBtn');
  const accountPopover = document.getElementById('accountPopover');
  const notifBtn = document.getElementById('notifBtn');
  const notifPanel = document.getElementById('notifPanel');
  const notifBadge = document.getElementById('notifBadge');
  const sidebarRecentList = document.getElementById('sidebarRecentList');

  // Navigation
  function switchView(viewName) {
    state.activeView = viewName;
    navItems.forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.view === viewName);
    });
    views.forEach((sec) => {
      sec.classList.toggle('active', sec.dataset.viewSection === viewName);
    });
    closeMobileSidebar();

    if (viewName === 'docs') renderDocs();
    if (viewName === 'library') renderLibrary();
    if (viewName === 'history') renderHistory();
  }

  function closeMobileSidebar() {
    sidebar.classList.remove('open');
    sidebarBackdrop.classList.remove('open');
  }

  navItems.forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });

  document.getElementById('brandHomeBtn').addEventListener('click', () => {
    startNewChat();
    switchView('chat');
  });

  document.getElementById('mobileMenuBtn').addEventListener('click', () => {
    sidebar.classList.add('open');
    sidebarBackdrop.classList.add('open');
  });
  sidebarBackdrop.addEventListener('click', closeMobileSidebar);

  // Quick action cards
  document.querySelectorAll('.quick-card').forEach((card) => {
    card.addEventListener('click', () => {
      const action = card.dataset.quick;
      if (action === 'new-search') {
        startNewChat();
        chatInput.focus();
      } else if (action === 'library') {
        switchView('library');
      } else if (action === 'history') {
        switchView('history');
      } else if (action === 'docs') {
        switchView('docs');
      }
    });
  });

  // Suggestion chips
  document.querySelectorAll('.suggestion-chips .chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      chatInput.value = chip.dataset.prompt || '';
      autoResizeTextarea();
      sendMessage();
    });
  });

  // Global top search (removed from chat header; guard cleanly if absent)
  document.getElementById('globalSearchForm')?.addEventListener('submit', (e) => {
    e.preventDefault();
    const q = document.getElementById('globalSearchInput')?.value.trim();
    if (!q) return;
    switchView('chat');
    chatInput.value = q;
    autoResizeTextarea();
    sendMessage();
  });

  // Keyboard shortcut "/" focuses history search when available
  document.addEventListener('keydown', (e) => {
    if (e.key === '/' && !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) {
      const target = document.getElementById('historySearchInput') || chatInput;
      if (target) {
        e.preventDefault();
        target.focus();
      }
    }
    if (e.key === 'Escape') {
      closeAllPopovers();
      closeAllModals();
    }
  });

  // Popovers
  function closeAllPopovers() {
    accountPopover.hidden = true;
    accountBtn.setAttribute('aria-expanded', 'false');
    notifPanel.hidden = true;
    notifBtn.setAttribute('aria-expanded', 'false');
    modeMenu.hidden = true;
    modeBtn.setAttribute('aria-expanded', 'false');
  }

  accountBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const willOpen = accountPopover.hidden;
    closeAllPopovers();
    accountPopover.hidden = !willOpen;
    accountBtn.setAttribute('aria-expanded', String(willOpen));
  });

  document.getElementById('profilePillBtn').addEventListener('click', (e) => {
    e.stopPropagation();
    closeAllPopovers();
    renderAccountPage();
    switchView('account');
  });

  notifBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const willOpen = notifPanel.hidden;
    closeAllPopovers();
    notifPanel.hidden = !willOpen;
    notifBtn.setAttribute('aria-expanded', String(willOpen));
  });

  document.getElementById('markReadBtn').addEventListener('click', () => {
    document.querySelectorAll('.notif-item.unread').forEach((el) => el.classList.remove('unread'));
    notifBadge.hidden = true;
    showToast('All notifications marked as read');
  });

  document.getElementById('helpBtn')?.addEventListener('click', () => {
    openInfoModal(
      'Help & Keyboard Shortcuts',
      `<div class="form-stack">
        <div class="swatch-row"><strong>/</strong><div class="swatch-info"><small>Focus global search bar</small></div></div>
        <div class="swatch-row"><strong>Enter</strong><div class="swatch-info"><small>Send message from chat composer (Shift+Enter for new line)</small></div></div>
        <div class="swatch-row"><strong>Drag &amp; Drop</strong><div class="swatch-info"><small>Drop images or documents directly onto the chat input box</small></div></div>
        <div class="swatch-row"><strong>Esc</strong><div class="swatch-info"><small>Close open dropdowns or modals</small></div></div>
      </div>`
    );
  });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('.account-popover') && !e.target.closest('#accountBtn')) {
      accountPopover.hidden = true;
      accountBtn.setAttribute('aria-expanded', 'false');
    }
    if (!e.target.closest('.notif-panel') && !e.target.closest('#notifBtn')) {
      notifPanel.hidden = true;
      notifBtn.setAttribute('aria-expanded', 'false');
    }
    if (!e.target.closest('.mode-select-wrap')) {
      modeMenu.hidden = true;
      modeBtn.setAttribute('aria-expanded', 'false');
    }
  });

  // Account popover menu items
  accountPopover.addEventListener('click', (e) => {
    const item = e.target.closest('.popover-item');
    if (!item) return;
    const action = item.dataset.action;
    closeAllPopovers();
    if (action === 'open-settings') {
      renderAccountPage();
      switchView('account');
    } else if (action === 'export-chats') {
      const blob = new Blob([JSON.stringify(state.chats, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'ai-web-search-history.json';
      a.click();
      URL.revokeObjectURL(url);
      showToast('Chat history exported as JSON');
    } else if (action === 'open-palette') {
      openPaletteModal();
    } else if (action === 'sign-out') {
      localStorage.removeItem('ai_wsr_auth_session_v1');
      sessionStorage.removeItem('ai_wsr_auth_session_v1');
      window.location.href = 'login.html';
    }
  });

  function renderAccountPage() {
    const session = window.AIWSRApi?.getSession?.() || {};
    const displayName = session.name || 'Researcher';
    const email = session.email || 'Not signed in';
    const initial = displayName.charAt(0).toUpperCase();
    const photoUrl = session.profileImageUrl || '';

    const avatarEl = document.getElementById('accountPageAvatar');
    const nameEl = document.getElementById('accountPageName');
    const emailEl = document.getElementById('accountPageEmail');
    const detailNameEl = document.getElementById('accountDetailName');
    const detailEmailEl = document.getElementById('accountDetailEmail');
    const removeBtn = document.getElementById('removePhotoBtn');

    if (avatarEl) {
      avatarEl.innerHTML = photoUrl
        ? `<img src="${escapeHTML(photoUrl)}" alt="${escapeHTML(displayName)}" />`
        : escapeHTML(initial);
    }
    if (nameEl) nameEl.textContent = displayName;
    if (emailEl) emailEl.textContent = email;
    if (detailNameEl) detailNameEl.textContent = displayName;
    if (detailEmailEl) detailEmailEl.textContent = email;
    if (removeBtn) removeBtn.hidden = !photoUrl;
  }

  function updateSessionPhoto(dataUrl) {
    const key = 'ai_wsr_auth_session_v1';
    const inLocal = localStorage.getItem(key) !== null;
    const raw = inLocal ? localStorage.getItem(key) : sessionStorage.getItem(key);
    if (!raw) return;
    try {
      const parsed = JSON.parse(raw);
      parsed.profileImageUrl = dataUrl;
      (inLocal ? localStorage : sessionStorage).setItem(key, JSON.stringify(parsed));
    } catch {
      // ignore storage errors
    }
    syncAuthenticatedUserUI();
    renderAccountPage();
  }

  function logoutUser() {
    localStorage.removeItem('ai_wsr_auth_session_v1');
    sessionStorage.removeItem('ai_wsr_auth_session_v1');
    window.location.href = 'login.html';
  }

  document.getElementById('accountBackToChatBtn')?.addEventListener('click', () => switchView('chat'));
  document.getElementById('accountLogoutBtn')?.addEventListener('click', logoutUser);
  document.getElementById('uploadPhotoBtn')?.addEventListener('click', () => {
    document.getElementById('accountPhotoInput')?.click();
  });
  document.getElementById('accountPhotoInput')?.addEventListener('change', (e) => {
    const file = (e.target.files || [])[0];
    if (!file || !file.type.startsWith('image/')) return;
    const reader = new FileReader();
    reader.onload = () => {
      updateSessionPhoto(reader.result);
      showToast('Profile picture updated');
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  });
  document.getElementById('removePhotoBtn')?.addEventListener('click', () => {
    updateSessionPhoto('');
    showToast('Profile picture removed');
  });

  function openAccountSettingsModal() {
    renderAccountPage();
    switchView('account');
  }

  function openPaletteModal() {
    openInfoModal(
      'Final Theme Color Palette',
      `<div class="swatch-list">
        <div class="swatch-row"><div class="swatch-box" style="background:#1579E6"></div><div class="swatch-info"><strong>Primary Blue — #1579E6</strong><small>Landing accents, active nav, secondary buttons</small></div></div>
        <div class="swatch-row"><div class="swatch-box" style="background:#0A1F44"></div><div class="swatch-info"><strong>Deep Navy — #0A1F44</strong><small>Sidebar, primary buttons, headings</small></div></div>
        <div class="swatch-row"><div class="swatch-box" style="background:#FFFFFF"></div><div class="swatch-info"><strong>White — #FFFFFF</strong><small>Cards, chat input, sidebar text &amp; icons</small></div></div>
        <div class="swatch-row"><div class="swatch-box" style="background:#EAF3FF"></div><div class="swatch-info"><strong>Light Blue — #EAF3FF</strong><small>Main chat workspace &amp; subtle hovers</small></div></div>
        <div class="swatch-row"><div class="swatch-box" style="background:#D5E5F8"></div><div class="swatch-info"><strong>Border — #D5E5F8</strong><small>Clean separators, card &amp; input outlines</small></div></div>
      </div>`
    );
  }

  // Modals
  function openInfoModal(title, bodyHTML, footerHTML) {
    document.getElementById('infoModalTitle').textContent = title;
    document.getElementById('infoModalBody').innerHTML = bodyHTML;
    document.getElementById('infoModalFooter').innerHTML =
      footerHTML || `<button class="btn-primary" data-close-modal="infoModal" type="button">Done</button>`;
    document.getElementById('infoModal').hidden = false;
  }

  function closeAllModals() {
    document.getElementById('libraryModal').hidden = true;
    document.getElementById('infoModal').hidden = true;
  }

  document.addEventListener('click', (e) => {
    const closeTarget = e.target.closest('[data-close-modal]');
    if (closeTarget) {
      document.getElementById(closeTarget.dataset.closeModal).hidden = true;
    }
    if (e.target.classList.contains('modal-backdrop')) {
      e.target.hidden = true;
    }
  });

  // Web Search mode selector
  function setSearchMode(mode) {
    state.searchMode = mode;
    modeBtnLabel.textContent = mode;
    chatModeBadge.textContent = mode;
    modeMenu.querySelectorAll('.mode-option').forEach((opt) => {
      opt.classList.toggle('active', opt.dataset.mode === mode);
    });
  }

  modeBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    const willOpen = modeMenu.hidden;
    closeAllPopovers();
    modeMenu.hidden = !willOpen;
    modeBtn.setAttribute('aria-expanded', String(willOpen));
  });

  modeMenu.querySelectorAll('.mode-option').forEach((opt) => {
    opt.addEventListener('click', () => {
      setSearchMode(opt.dataset.mode);
      modeMenu.hidden = true;
      modeBtn.setAttribute('aria-expanded', 'false');
      showToast(`Switched mode to ${opt.dataset.mode}`);
    });
  });

  // Chat Input & Attachments
  function autoResizeTextarea() {
    chatInput.style.height = 'auto';
    chatInput.style.height = Math.min(chatInput.scrollHeight, 140) + 'px';
  }
  chatInput.addEventListener('input', autoResizeTextarea);
  chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });

  const imageFileInput = document.getElementById('imageFileInput');
  const docFileInput = document.getElementById('docFileInput');
  const attachMenu = document.getElementById('attachMenu');
  const quickAttachBtn = document.getElementById('quickAttachBtn');

  function closeAttachMenu() {
    if (attachMenu) attachMenu.hidden = true;
    quickAttachBtn?.setAttribute('aria-expanded', 'false');
  }

  quickAttachBtn?.addEventListener('click', (e) => {
    e.stopPropagation();
    const willOpen = attachMenu.hidden;
    closeAllPopovers();
    attachMenu.hidden = !willOpen;
    quickAttachBtn.setAttribute('aria-expanded', String(willOpen));
  });

  document.addEventListener('click', (e) => {
    if (!e.target.closest('.attach-menu-wrap')) closeAttachMenu();
  });

  document.getElementById('uploadImageBtn')?.addEventListener('click', () => {
    closeAttachMenu();
    imageFileInput.click();
  });
  document.getElementById('uploadFileBtn')?.addEventListener('click', () => {
    closeAttachMenu();
    docFileInput.click();
  });

  imageFileInput.addEventListener('change', (e) => {
    handleIncomingFiles(Array.from(e.target.files || []));
    imageFileInput.value = '';
  });
  docFileInput.addEventListener('change', (e) => {
    handleIncomingFiles(Array.from(e.target.files || []));
    docFileInput.value = '';
  });

  function handleIncomingFiles(files) {
    if (!files.length) return;
    files.forEach((file) => {
      const isImg = file.type.startsWith('image/');
      const id = 'att-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6);
      if (isImg) {
        const reader = new FileReader();
        reader.onload = () => {
          state.attachments.push({ id, type: 'Image', name: file.name, preview: reader.result });
          renderAttachments();
        };
        reader.readAsDataURL(file);
      } else {
        const ext = (file.name.split('.').pop() || 'FILE').toUpperCase();
        state.attachments.push({ id, type: ext, name: file.name, preview: null });
        renderAttachments();
      }
    });
    showToast(`Attached ${files.length} file${files.length > 1 ? 's' : ''}`);
  }

  // Drag & Drop support
  const composerWrap = document.getElementById('composerWrap');
  const dropOverlay = document.getElementById('dropOverlay');

  composerWrap.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropOverlay.hidden = false;
  });
  composerWrap.addEventListener('dragleave', (e) => {
    if (!composerWrap.contains(e.relatedTarget)) {
      dropOverlay.hidden = true;
    }
  });
  composerWrap.addEventListener('drop', (e) => {
    e.preventDefault();
    dropOverlay.hidden = true;
    handleIncomingFiles(Array.from(e.dataTransfer.files || []));
  });

  // Choose from Library modal
  document.getElementById('chooseLibraryBtn')?.addEventListener('click', () => {
    closeAttachMenu();
    openLibraryPicker();
  });

  function openLibraryPicker() {
    state.selectedLibraryIds.clear();
    const grid = document.getElementById('modalLibraryGrid');
    grid.innerHTML = state.library
      .map((item) => {
        const thumb = item.preview
          ? `<img src="${item.preview}" alt="${escapeHTML(item.name)}" />`
          : `<div class="attach-file-inner"><span class="file-badge ${item.type === 'PDF' ? 'pdf' : ''}">${escapeHTML(item.type)}</span></div>`;
        return `
          <button class="modal-lib-option" type="button" data-lib-id="${escapeHTML(item.id)}">
            <div class="modal-lib-preview">${thumb}</div>
            <div class="modal-lib-label">${escapeHTML(item.name)}</div>
          </button>
        `;
      })
      .join('');

    grid.querySelectorAll('.modal-lib-option').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.dataset.libId;
        if (state.selectedLibraryIds.has(id)) {
          state.selectedLibraryIds.delete(id);
          btn.classList.remove('selected');
        } else {
          state.selectedLibraryIds.add(id);
          btn.classList.add('selected');
        }
      });
    });

    document.getElementById('libraryModal').hidden = false;
  }

  document.getElementById('attachSelectedLibraryBtn').addEventListener('click', () => {
    let added = 0;
    state.selectedLibraryIds.forEach((id) => {
      const item = state.library.find((l) => l.id === id);
      if (item && !state.attachments.some((a) => a.name === item.name)) {
        state.attachments.push({
          id: 'att-lib-' + Date.now() + '-' + added,
          type: item.type,
          name: item.name,
          preview: item.preview || null
        });
        added++;
      }
    });
    renderAttachments();
    document.getElementById('libraryModal').hidden = true;
    if (added > 0) showToast(`Attached ${added} item${added > 1 ? 's' : ''} from Library`);
  });

  function renderAttachments() {
    if (!state.attachments.length) {
      attachmentPreviews.innerHTML = '';
      return;
    }

    const cardsHTML = state.attachments
      .map((att) => {
        const isImg = att.type === 'Image' && att.preview;
        const inner = isImg
          ? `<img src="${att.preview}" alt="${escapeHTML(att.name)}" />`
          : `<div class="attach-file-inner">
               <span class="file-badge ${att.type === 'PDF' ? 'pdf' : ''}">${escapeHTML(att.type)}</span>
               <span class="attach-file-name" title="${escapeHTML(att.name)}">${escapeHTML(att.name)}</span>
             </div>`;
        return `
          <div class="attach-card" title="${escapeHTML(att.name)}">
            ${inner}
            <button class="attach-remove" type="button" data-remove-att="${escapeHTML(att.id)}" aria-label="Remove ${escapeHTML(att.name)}">&times;</button>
          </div>
        `;
      })
      .join('');

    attachmentPreviews.innerHTML = `
      ${cardsHTML}
      <button class="clear-all-btn" id="clearAllAttachmentsBtn" type="button">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14M10 11v6M14 11v6"/>
        </svg>
        <span>Clear All</span>
      </button>
    `;

    attachmentPreviews.querySelectorAll('[data-remove-att]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.dataset.removeAtt;
        state.attachments = state.attachments.filter((a) => a.id !== id);
        renderAttachments();
      });
    });

    const clearBtn = document.getElementById('clearAllAttachmentsBtn');
    if (clearBtn) {
      clearBtn.addEventListener('click', () => {
        state.attachments = [];
        renderAttachments();
        showToast('Cleared all attachments');
      });
    }
  }

  // Chat Engine
  function startNewChat() {
    state.currentChatId = null;
    if (heroBanner) heroBanner.hidden = true;
    if (quickCards) quickCards.hidden = true;
    chatThreadHeader.hidden = true;
    chatMessages.innerHTML = '';
    chatMessages.appendChild(chatEmpty);
    chatEmpty.hidden = false;
    chatInput.value = '';
    autoResizeTextarea();
  }

  document.getElementById('resetChatBtn').addEventListener('click', startNewChat);
  document.getElementById('historyNewChatBtn').addEventListener('click', () => {
    startNewChat();
    switchView('chat');
    chatInput.focus();
  });

  document.getElementById('sendBtn').addEventListener('click', () => {
    if (state.activeStreamController) {
      state.activeStreamController.abort();
      state.activeStreamController = null;
      state.isGenerating = false;
      updateSendButtonState(false);
      showToast('Streaming stopped');
      return;
    }
    sendMessage();
  });

  function updateSendButtonState(isStreaming) {
    const sendBtn = document.getElementById('sendBtn');
    const label = sendBtn.querySelector('span');
    if (label) label.textContent = isStreaming ? 'Stop' : 'Send';
    sendBtn.setAttribute('aria-label', isStreaming ? 'Stop streaming' : 'Send message');
  }

  function mapModeToApi(mode) {
    if (mode === 'Deep Research') return 'deep_research';
    if (mode === 'URL Analysis') return 'url_analysis';
    if (mode === 'Docs Only') return 'docs_only';
    return 'web_search';
  }

  function syncAuthenticatedUserUI() {
    const session = window.AIWSRApi?.getSession?.();
    if (!session) return;
    const displayName = session.name || 'Researcher';
    const email = session.email || '';
    const initial = displayName.charAt(0).toUpperCase();

    const profileName = document.querySelector('.profile-name');
    const profileAvatar = document.querySelector('.profile-avatar');
    const popName = document.querySelector('.popover-name');
    const popEmail = document.querySelector('.popover-email');
    const popAvatar = document.querySelector('.popover-avatar');

    if (profileName) profileName.textContent = displayName;
    if (profileAvatar) {
      profileAvatar.innerHTML = session.profileImageUrl
        ? `<img src="${escapeHTML(session.profileImageUrl)}" alt="${escapeHTML(displayName)}" />`
        : escapeHTML(initial);
    }
    if (popName) popName.textContent = displayName;
    if (popEmail && email) popEmail.textContent = email;
    if (popAvatar) {
      popAvatar.innerHTML = session.profileImageUrl
        ? `<img src="${escapeHTML(session.profileImageUrl)}" alt="${escapeHTML(displayName)}" />`
        : escapeHTML(initial);
    }
    renderAccountPage();
  }

  async function sendMessage() {
    if (state.isGenerating) return;
    const text = chatInput.value.trim();
    const attached = [...state.attachments];
    if (!text && !attached.length) {
      chatInput.focus();
      showToast('Enter a prompt or attach a file to begin');
      return;
    }

    const promptText = text || `Analyze ${attached.length} attached item${attached.length > 1 ? 's' : ''}`;

    // Create or get active chat thread
    let chat = state.chats.find((c) => c.id === state.currentChatId);
    if (!chat) {
      chat = {
        id: 'chat-' + Date.now(),
        title: promptText.length > 44 ? promptText.slice(0, 44) + '…' : promptText,
        mode: state.searchMode,
        updatedAt: 'Just now',
        messages: []
      };
      state.chats.unshift(chat);
      state.currentChatId = chat.id;
    }

    chat.messages.push({
      role: 'user',
      text: promptText,
      time: nowTime(),
      attachments: attached
    });
    chat.updatedAt = 'Just now';

    chatInput.value = '';
    autoResizeTextarea();
    state.attachments = [];
    renderAttachments();
    saveState();
    renderRecentSidebar();
    renderActiveChat(chat);

    // Prepare assistant message placeholder for live SSE token streaming
    const assistantMsg = {
      role: 'assistant',
      text: '',
      time: nowTime(),
      sources: []
    };
    chat.messages.push(assistantMsg);
    renderActiveChat(chat);

    const api = window.AIWSRApi;
    if (!api || !api.streamChat) {
      assistantMsg.text = 'API client is not loaded.';
      renderActiveChat(chat);
      return;
    }

    state.isGenerating = true;
    const controller = new AbortController();
    state.activeStreamController = controller;
    updateSendButtonState(true);

    const historyMessages = chat.messages
      .slice(0, -1)
      .filter((m) => m.role === 'user' || m.role === 'assistant')
      .map((m) => ({ role: m.role, content: m.text }));

    try {
      await api.streamChat(
        {
          messages: historyMessages,
          mode: mapModeToApi(state.searchMode),
          use_web_search: state.searchMode === 'Web Search' || state.searchMode === 'Deep Research',
          session_id: chat.id
        },
        {
          signal: controller.signal,
          onSources: (sources) => {
            assistantMsg.sources = sources.map((s) => ({
              title: s.title || s.url,
              url: s.url
            }));
          },
          onToken: (token) => {
            assistantMsg.text += token;
            renderActiveChat(chat);
          },
          onDone: (payload) => {
            if (payload && Array.isArray(payload.sources) && payload.sources.length) {
              assistantMsg.sources = payload.sources.map((s) => ({
                title: s.title || s.url,
                url: s.url
              }));
            }
            if (!assistantMsg.text.trim()) {
              assistantMsg.text = 'No response text was returned by the server.';
            }
            saveState();
            renderActiveChat(chat);
          },
          onError: (err) => {
            assistantMsg.text = `Error: ${err.message}`;
            showToast(err.message);
            saveState();
            renderActiveChat(chat);
          }
        }
      );
    } catch {
      // Handled via onError callback
    } finally {
      state.isGenerating = false;
      state.activeStreamController = null;
      updateSendButtonState(false);
    }
  }

  function buildAIResponse(query, mode, attached) {
    const attachNote = attached.length
      ? ` I also reviewed your ${attached.length} attached item${attached.length > 1 ? 's' : ''} (${attached.map((a) => a.name).join(', ')}).`
      : '';
    return {
      role: 'assistant',
      text: `[${mode}] Here is a concise research synthesis for "${query}".${attachNote}\n\n• Key Finding: Cross-referencing authoritative sources improves answer accuracy and eliminates unsupported claims.\n• Recommended Approach: Combine semantic vector retrieval with lexical keyword ranking and surface inline citations for every claim.\n• Next Step: Use URL Search to extract full structured details from any specific link, or save notes directly into your Library.`,
      time: nowTime(),
      sources: [
        { title: 'Primary Research Index', url: '#docs' },
        { title: mode + ' Results', url: '#url' },
        { title: 'Verified Knowledge Base', url: '#library' }
      ]
    };
  }

  function formatInlineMarkdown(escaped) {
    return escaped
      // Inline code
      .replace(/`([^`]+)`/g, '<code class="md-code">$1</code>')
      // Bold
      .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
      // Italic
      .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')
      // Inline citation pills like [1] or [1, 3, 4]
      .replace(/\[(\d+(?:\s*,\s*\d+)*)\]/g, '<span class="md-cite">[$1]</span>');
  }

  function renderMarkdown(rawText) {
    const text = (rawText || '').replace(/\r\n/g, '\n');
    if (!text.trim()) return '';

    const lines = text.split('\n');
    const out = [];
    let inList = false;
    let listType = 'ul';
    let inCodeBlock = false;
    let codeLines = [];

    function closeList() {
      if (inList) {
        out.push(`</${listType}>`);
        inList = false;
      }
    }

    for (const rawLine of lines) {
      if (rawLine.trim().startsWith('```')) {
        closeList();
        if (!inCodeBlock) {
          inCodeBlock = true;
          codeLines = [];
        } else {
          out.push(`<pre class="md-pre"><code>${escapeHTML(codeLines.join('\n'))}</code></pre>`);
          inCodeBlock = false;
        }
        continue;
      }

      if (inCodeBlock) {
        codeLines.push(rawLine);
        continue;
      }

      const trimmed = rawLine.trim();
      if (!trimmed) {
        closeList();
        continue;
      }

      // Headings (#, ##, ###)
      const hMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
      if (hMatch) {
        closeList();
        const level = Math.min(4, Math.max(2, hMatch[1].length + 1));
        const cleanHeading = hMatch[2].replace(/^\*\*(.*)\*\*$/, '$1');
        out.push(`<h${level} class="md-h">${formatInlineMarkdown(escapeHTML(cleanHeading))}</h${level}>`);
        continue;
      }

      // Bullet list (* or -)
      const ulMatch = trimmed.match(/^[*\-•]\s+(.*)$/);
      if (ulMatch) {
        if (!inList || listType !== 'ul') {
          closeList();
          out.push('<ul class="md-list">');
          inList = true;
          listType = 'ul';
        }
        out.push(`<li>${formatInlineMarkdown(escapeHTML(ulMatch[1]))}</li>`);
        continue;
      }

      // Numbered list (1. )
      const olMatch = trimmed.match(/^\d+\.\s+(.*)$/);
      if (olMatch) {
        if (!inList || listType !== 'ol') {
          closeList();
          out.push('<ol class="md-list">');
          inList = true;
          listType = 'ol';
        }
        out.push(`<li>${formatInlineMarkdown(escapeHTML(olMatch[1]))}</li>`);
        continue;
      }

      closeList();
      out.push(`<p class="md-p">${formatInlineMarkdown(escapeHTML(trimmed))}</p>`);
    }

    closeList();
    if (inCodeBlock) {
      out.push(`<pre class="md-pre"><code>${escapeHTML(codeLines.join('\n'))}</code></pre>`);
    }
    return out.join('');
  }

  function renderActiveChat(chat) {
    heroBanner.hidden = true;
    quickCards.hidden = true;
    chatThreadHeader.hidden = false;
    chatThreadTitle.textContent = chat.title;
    chatModeBadge.textContent = chat.mode || state.searchMode;

    chatMessages.innerHTML = '';
    chat.messages.forEach((msg) => {
      const row = document.createElement('div');
      row.className = `message-row ${msg.role}`;

      const avatar = `<div class="msg-avatar" aria-hidden="true">${msg.role === 'user' ? 'P' : 'AI'}</div>`;

      const attachmentsHTML = (msg.attachments && msg.attachments.length)
        ? `<div class="msg-attachments">
            ${msg.attachments.map((a) =>
              a.type === 'Image' && a.preview
                ? `<img class="msg-attach-img" src="${a.preview}" alt="${escapeHTML(a.name)}" />`
                : `<span class="msg-attach-file">${escapeHTML(a.name)}</span>`
            ).join('')}
          </div>`
        : '';

      const sourcesHTML = (msg.sources && msg.sources.length)
        ? `<div class="msg-sources">
            ${msg.sources.map((s) => `<a class="source-tag" href="${escapeHTML(s.url)}" data-internal-link="${escapeHTML(s.url)}">${escapeHTML(s.title)}</a>`).join('')}
          </div>`
        : '';

      const copyBtn = msg.role === 'assistant'
        ? `<button class="msg-copy-btn" type="button" data-copy-text="${escapeHTML(msg.text)}">Copy</button>`
        : '';

      const bodyHTML = msg.role === 'assistant'
        ? `<div class="md-content">${renderMarkdown(msg.text)}</div>`
        : `<div>${escapeHTML(msg.text).replace(/\n/g, '<br/>')}</div>`;

      row.innerHTML = `
        ${avatar}
        <div class="msg-bubble">
          ${bodyHTML}
          ${attachmentsHTML}
          ${sourcesHTML}
          <div class="msg-meta">
            <span>${escapeHTML(msg.time || '')}</span>
            ${copyBtn}
          </div>
        </div>
      `;

      chatMessages.appendChild(row);
    });

    // Attach copy handlers
    chatMessages.querySelectorAll('[data-copy-text]').forEach((btn) => {
      btn.addEventListener('click', () => {
        navigator.clipboard?.writeText(btn.dataset.copyText).catch(() => {});
        showToast('Response copied to clipboard');
      });
    });

    // Internal source tag routing
    chatMessages.querySelectorAll('[data-internal-link]').forEach((a) => {
      const target = a.dataset.internalLink;
      if (target.startsWith('#')) {
        a.addEventListener('click', (e) => {
          e.preventDefault();
          switchView(target.slice(1));
        });
      }
    });

    chatMessages.scrollTop = chatMessages.scrollHeight;
  }

  function appendTypingIndicator() {
    const row = document.createElement('div');
    row.className = 'message-row assistant';
    row.innerHTML = `
      <div class="msg-avatar" aria-hidden="true">AI</div>
      <div class="msg-bubble">
        <div class="typing-dots" aria-label="Searching and generating response">
          <span></span><span></span><span></span>
        </div>
      </div>
    `;
    chatMessages.appendChild(row);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return row;
  }

  function renderRecentSidebar() {
    const recent = state.chats.slice(0, 6);
    if (!recent.length) {
      sidebarRecentList.innerHTML = '<div style="padding:4px 12px;font-size:12px;color:rgba(255,255,255,0.45);">No recent chats yet</div>';
      return;
    }
    sidebarRecentList.innerHTML = recent
      .map((c) => `<button class="recent-thread-btn" type="button" data-open-chat="${escapeHTML(c.id)}"><span>${escapeHTML(c.title)}</span></button>`)
      .join('');
    sidebarRecentList.querySelectorAll('[data-open-chat]').forEach((btn) => {
      btn.addEventListener('click', () => openChatById(btn.dataset.openChat));
    });
  }

  function openChatById(id) {
    const chat = state.chats.find((c) => c.id === id);
    if (!chat) return;
    state.currentChatId = chat.id;
    switchView('chat');
    renderActiveChat(chat);
  }

  // ==========================================================================
  // URL Search View
  // ==========================================================================
  const urlInput = document.getElementById('urlInput');
  const urlResults = document.getElementById('urlResults');

  document.getElementById('urlSampleBtn').addEventListener('click', () => {
    urlInput.value = 'https://arxiv.org/abs/2312.10997';
    runUrlAnalysis(urlInput.value, document.getElementById('urlExtractMode').value);
  });

  document.querySelectorAll('[data-url]').forEach((chip) => {
    chip.addEventListener('click', () => {
      urlInput.value = chip.dataset.url;
      runUrlAnalysis(chip.dataset.url, document.getElementById('urlExtractMode').value);
    });
  });

  document.getElementById('urlSearchForm').addEventListener('submit', (e) => {
    e.preventDefault();
    const url = urlInput.value.trim();
    if (!url) return;
    runUrlAnalysis(url, document.getElementById('urlExtractMode').value);
  });

  async function runUrlAnalysis(url, mode) {
    let host = url;
    try { host = new URL(url).hostname; } catch { /* ignore */ }
    const card = document.createElement('div');
    card.className = 'card url-result-card';
    card.innerHTML = `
      <div class="url-result-head">
        <div>
          <span class="chat-thread-badge">${escapeHTML(mode)}</span>
          <h3 style="margin-top:8px;">Indexing ${escapeHTML(host)}...</h3>
          <a class="url-result-link" href="${escapeHTML(url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(url)}</a>
        </div>
      </div>
      <p class="url-result-body">Submitting URL to backend extraction and indexing pipeline...</p>
    `;
    urlResults.prepend(card);

    try {
      const meta = await window.AIWSRApi.researchUrl(url);
      card.innerHTML = `
        <div class="url-result-head">
          <div>
            <span class="chat-thread-badge">${escapeHTML(meta.status || 'indexed')}</span>
            <h3 style="margin-top:8px;">${escapeHTML(meta.page_title || host)}</h3>
            <a class="url-result-link" href="${escapeHTML(meta.source_url || url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(meta.source_url || url)}</a>
          </div>
          <button class="btn-secondary btn-sm" type="button" data-send-url-chat="${escapeHTML(url)}">Discuss in Chat</button>
        </div>
        <p class="url-result-body">Indexed <strong>${Number(meta.chunk_count || 0)}</strong> chunks using <strong>${escapeHTML(meta.extractor || 'extractor')}</strong>.</p>
      `;
      card.querySelector('[data-send-url-chat]').addEventListener('click', () => {
        switchView('chat');
        setSearchMode('URL Analysis');
        chatInput.value = `Analyze this URL (${mode}): ${url}`;
        autoResizeTextarea();
        sendMessage();
      });
      showToast(`Indexed ${host}`);
    } catch (err) {
      card.querySelector('h3').textContent = `Could not index ${host}`;
      card.querySelector('.url-result-body').textContent = err.message || 'Backend request failed.';
      showToast(err.message || 'URL indexing failed');
    }
  }

  // ==========================================================================
  // Documentation Search View
  // ==========================================================================
  const docsSearchInput = document.getElementById('docsSearchInput');
  const docsGrid = document.getElementById('docsGrid');

  docsSearchInput.addEventListener('input', renderDocs);
  document.querySelectorAll('#docsFilterPills .pill').forEach((pill) => {
    pill.addEventListener('click', () => {
      document.querySelectorAll('#docsFilterPills .pill').forEach((p) => p.classList.remove('active'));
      pill.classList.add('active');
      state.docsCategory = pill.dataset.category;
      renderDocs();
    });
  });

  function renderDocs() {
    const q = docsSearchInput.value.trim().toLowerCase();
    const filtered = DEFAULT_DOCS.filter((d) => {
      const catOk = state.docsCategory === 'All' || d.category === state.docsCategory;
      const qOk = !q || d.title.toLowerCase().includes(q) || d.summary.toLowerCase().includes(q) || d.category.toLowerCase().includes(q);
      return catOk && qOk;
    });

    if (!filtered.length) {
      docsGrid.innerHTML = '<div class="empty-state-card" style="grid-column:1/-1;">No documentation matches your search filter.</div>';
      return;
    }

    docsGrid.innerHTML = filtered
      .map((d) => `
        <article class="doc-card">
          <span class="doc-tag">${escapeHTML(d.category)}</span>
          <h3>${escapeHTML(d.title)}</h3>
          <p>${escapeHTML(d.summary)}</p>
          <div class="doc-footer">
            <span>${escapeHTML(d.updated)} &bull; ${escapeHTML(d.readTime)}</span>
            <button class="btn-ghost btn-sm" type="button" data-ask-doc="${escapeHTML(d.title)}">Ask AI</button>
          </div>
        </article>
      `)
      .join('');

    docsGrid.querySelectorAll('[data-ask-doc]').forEach((btn) => {
      btn.addEventListener('click', () => {
        switchView('chat');
        setSearchMode('Docs Only');
        chatInput.value = `Explain key concepts from "${btn.dataset.askDoc}".`;
        autoResizeTextarea();
        sendMessage();
      });
    });
  }

  // ==========================================================================
  // Library View
  // ==========================================================================
  const librarySearchInput = document.getElementById('librarySearchInput');
  const libraryGrid = document.getElementById('libraryGrid');
  const libraryUploadInput = document.getElementById('libraryUploadInput');

  librarySearchInput.addEventListener('input', renderLibrary);
  document.getElementById('libraryUploadBtn').addEventListener('click', () => libraryUploadInput.click());

  libraryUploadInput.addEventListener('change', (e) => {
    const files = Array.from(e.target.files || []);
    files.forEach((file) => {
      const isImg = file.type.startsWith('image/');
      const ext = isImg ? 'Image' : (file.name.split('.').pop() || 'FILE').toUpperCase();
      const id = 'lib-' + Date.now() + '-' + Math.random().toString(36).slice(2, 6);
      if (isImg) {
        const reader = new FileReader();
        reader.onload = () => {
          state.library.unshift({
            id,
            type: 'Image',
            name: file.name,
            meta: `Image • ${(file.size / 1024).toFixed(0)} KB • Just added`,
            preview: reader.result
          });
          saveState();
          renderLibrary();
        };
        reader.readAsDataURL(file);
      } else {
        state.library.unshift({
          id,
          type: ext === 'PDF' ? 'PDF' : ext,
          name: file.name,
          meta: `${ext} • ${(file.size / 1024).toFixed(0)} KB • Just added`,
          preview: null
        });
        saveState();
        renderLibrary();
      }
    });
    libraryUploadInput.value = '';
    if (files.length) showToast(`Added ${files.length} resource${files.length > 1 ? 's' : ''} to Library`);
  });

  document.getElementById('libraryNewNoteBtn').addEventListener('click', () => {
    openInfoModal(
      'Add Research Note',
      `<div class="form-stack">
        <label class="form-label">Title
          <input class="form-input" id="noteTitleInput" placeholder="e.g., Search Ranking Observations" />
        </label>
        <label class="form-label">Content
          <textarea class="form-textarea" id="noteBodyInput" rows="4" placeholder="Write key insights, links, or summaries..."></textarea>
        </label>
      </div>`,
      `<button class="btn-secondary" data-close-modal="infoModal" type="button">Cancel</button>
       <button class="btn-primary" id="saveNoteBtn" type="button">Save Note</button>`
    );
    document.getElementById('saveNoteBtn').addEventListener('click', () => {
      const title = document.getElementById('noteTitleInput').value.trim();
      const content = document.getElementById('noteBodyInput').value.trim();
      if (!title) {
        showToast('Please enter a note title');
        return;
      }
      state.library.unshift({
        id: 'lib-note-' + Date.now(),
        type: 'Note',
        name: title,
        meta: 'Note • Saved just now',
        content
      });
      saveState();
      renderLibrary();
      closeAllModals();
      showToast('Note saved to Library');
    });
  });

  document.querySelectorAll('#libraryFilterPills .pill').forEach((pill) => {
    pill.addEventListener('click', () => {
      document.querySelectorAll('#libraryFilterPills .pill').forEach((p) => p.classList.remove('active'));
      pill.classList.add('active');
      state.libraryType = pill.dataset.type;
      renderLibrary();
    });
  });

  function renderLibrary() {
    const q = librarySearchInput.value.trim().toLowerCase();
    const filtered = state.library.filter((item) => {
      const typeOk = state.libraryType === 'All' || item.type === state.libraryType;
      const qOk = !q || item.name.toLowerCase().includes(q) || (item.meta || '').toLowerCase().includes(q);
      return typeOk && qOk;
    });

    if (!filtered.length) {
      libraryGrid.innerHTML = '<div class="empty-state-card" style="grid-column:1/-1;">No library items match your filter.</div>';
      return;
    }

    libraryGrid.innerHTML = filtered
      .map((item) => {
        const thumb = item.preview
          ? `<img src="${item.preview}" alt="${escapeHTML(item.name)}" />`
          : `<div class="lib-thumb-icon">
               <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>
               <span class="file-badge ${item.type === 'PDF' ? 'pdf' : ''}">${escapeHTML(item.type)}</span>
             </div>`;
        return `
          <article class="lib-card">
            <div class="lib-thumb">${thumb}</div>
            <div class="lib-body">
              <h3 class="lib-title" title="${escapeHTML(item.name)}">${escapeHTML(item.name)}</h3>
              <div class="lib-meta">${escapeHTML(item.meta)}</div>
              <div class="lib-actions">
                <button class="btn-secondary btn-sm" type="button" data-attach-lib="${escapeHTML(item.id)}" style="flex:1;">Use in Chat</button>
                <button class="btn-ghost btn-sm" type="button" data-del-lib="${escapeHTML(item.id)}" aria-label="Delete ${escapeHTML(item.name)}">Delete</button>
              </div>
            </div>
          </article>
        `;
      })
      .join('');

    libraryGrid.querySelectorAll('[data-attach-lib]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const item = state.library.find((l) => l.id === btn.dataset.attachLib);
        if (!item) return;
        if (!state.attachments.some((a) => a.name === item.name)) {
          state.attachments.push({
            id: 'att-lib-' + Date.now(),
            type: item.type,
            name: item.name,
            preview: item.preview || null
          });
        }
        renderAttachments();
        switchView('chat');
        chatInput.focus();
        showToast(`Attached "${item.name}" to chat`);
      });
    });

    libraryGrid.querySelectorAll('[data-del-lib]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.library = state.library.filter((l) => l.id !== btn.dataset.delLib);
        saveState();
        renderLibrary();
        showToast('Removed item from Library');
      });
    });
  }

  // ==========================================================================
  // History Chats View
  // ==========================================================================
  const historySearchInput = document.getElementById('historySearchInput');
  const historyList = document.getElementById('historyList');

  historySearchInput.addEventListener('input', renderHistory);

  document.getElementById('clearHistoryBtn').addEventListener('click', () => {
    if (!state.chats.length) return;
    state.chats = [];
    state.currentChatId = null;
    saveState();
    renderHistory();
    renderRecentSidebar();
    startNewChat();
    showToast('Cleared all chat history');
  });

  function renderHistory() {
    const q = historySearchInput.value.trim().toLowerCase();
    const filtered = state.chats.filter((c) => !q || c.title.toLowerCase().includes(q) || (c.mode || '').toLowerCase().includes(q));

    if (!filtered.length) {
      historyList.innerHTML = '<div class="empty-state-card">No saved conversations found. Start a new chat to begin researching.</div>';
      return;
    }

    historyList.innerHTML = filtered
      .map((c) => `
        <div class="history-item">
          <div class="history-info">
            <h3>${escapeHTML(c.title)}</h3>
            <p>${escapeHTML(c.mode || 'Web Search')} &bull; ${c.messages.length} message${c.messages.length !== 1 ? 's' : ''} &bull; ${escapeHTML(c.updatedAt)}</p>
          </div>
          <div class="history-actions">
            <button class="btn-secondary btn-sm" type="button" data-resume-chat="${escapeHTML(c.id)}">Open Chat</button>
            <button class="btn-ghost btn-sm" type="button" data-delete-chat="${escapeHTML(c.id)}">Delete</button>
          </div>
        </div>
      `)
      .join('');

    historyList.querySelectorAll('[data-resume-chat]').forEach((btn) => {
      btn.addEventListener('click', () => openChatById(btn.dataset.resumeChat));
    });

    historyList.querySelectorAll('[data-delete-chat]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.dataset.deleteChat;
        state.chats = state.chats.filter((c) => c.id !== id);
        if (state.currentChatId === id) startNewChat();
        saveState();
        renderHistory();
        renderRecentSidebar();
        showToast('Conversation deleted');
      });
    });
  }

  // Initial render
  syncAuthenticatedUserUI();
  renderAttachments();
  renderRecentSidebar();
  renderDocs();
  renderLibrary();
  renderHistory();
})();
