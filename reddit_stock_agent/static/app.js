(() => {
  // ── State ─────────────────────────────────────────────────────────────────
  let ws = null;
  let liveCount = 0;
  let leaderboard = [];       // [{ticker, company, count}]
  let feedItems = [];         // newest first, capped at 200
  let windowHours = 24;
  let reconnectDelay = 1000;

  // ── DOM refs ──────────────────────────────────────────────────────────────
  const statusDot   = document.getElementById("statusDot");
  const statusLabel = document.getElementById("statusLabel");
  const lbEl        = document.getElementById("leaderboard");
  const feedEl      = document.getElementById("feed");
  const feedBadge   = document.getElementById("feedBadge");
  const totalEl     = document.getElementById("totalMentions");
  const topEl       = document.getElementById("topTicker");
  const uniqueEl    = document.getElementById("uniqueTickers");
  const liveEl      = document.getElementById("liveCount");
  const windowSel   = document.getElementById("windowSelect");

  // ── Utilities ─────────────────────────────────────────────────────────────
  function timeAgo(ts) {
    const diff = Math.floor(Date.now() / 1000) - ts;
    if (diff < 60)   return `${diff}s ago`;
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    return `${Math.floor(diff / 3600)}h ago`;
  }

  function tagHtml(matchType, postType) {
    const mTag = `<span class="tag tag-${matchType}">${matchType === "dollar" ? "$ticker" : matchType}</span>`;
    const pTag = `<span class="tag tag-${postType}">${postType}</span>`;
    return mTag + " " + pTag;
  }

  function esc(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // ── Render leaderboard ───────────────────────────────────────────────────
  function renderLeaderboard() {
    if (!leaderboard.length) {
      lbEl.innerHTML = '<p class="empty">No mentions yet in this window.</p>';
      return;
    }
    const max = leaderboard[0].count || 1;
    lbEl.innerHTML = leaderboard.map((row, i) => `
      <div class="lb-row">
        <span class="lb-rank">${i + 1}</span>
        <span class="lb-ticker">${esc(row.ticker)}</span>
        <span class="lb-company">${esc(row.company)}</span>
        <span class="lb-count">${row.count.toLocaleString()}</span>
        <div class="lb-bar-wrap">
          <div class="lb-bar" style="width:${Math.round((row.count / max) * 100)}%"></div>
        </div>
      </div>
    `).join("");
  }

  // ── Render feed ───────────────────────────────────────────────────────────
  function renderFeed() {
    feedBadge.textContent = feedItems.length;
    feedEl.innerHTML = feedItems.map(item => `
      <div class="feed-item">
        <div class="feed-meta">
          <span class="feed-ticker">${esc(item.ticker)}</span>
          <span class="feed-company">${esc(item.company)}</span>
          ${tagHtml(item.match_type, item.post_type)}
          <span class="feed-sub">r/${esc(item.subreddit)}</span>
          <span class="feed-time">${timeAgo(item.ts)}</span>
        </div>
        <div class="feed-snippet">
          <a href="${esc(item.url)}" target="_blank" rel="noopener">
            ${esc(item.snippet || "(no text)")}
          </a>
        </div>
      </div>
    `).join("");
  }

  // ── Update stats bar ──────────────────────────────────────────────────────
  async function refreshStats() {
    try {
      const [stats, top] = await Promise.all([
        fetch(`/api/stats?hours=${windowHours}`).then(r => r.json()),
        fetch(`/api/top?hours=${windowHours}`).then(r => r.json()),
      ]);
      totalEl.textContent  = (stats.total_mentions || 0).toLocaleString();
      topEl.textContent    = stats.top_ticker ? stats.top_ticker.ticker : "—";
      uniqueEl.textContent = top.length;
      leaderboard = top;
      renderLeaderboard();
    } catch { /* network hiccup, skip */ }
  }

  // ── WebSocket ─────────────────────────────────────────────────────────────
  function setStatus(state) {
    statusDot.className = "status-dot " + state;
    statusLabel.textContent =
      state === "connected" ? "Live" : state === "error" ? "Error" : "Connecting…";
  }

  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);

    ws.onopen = () => {
      setStatus("connected");
      reconnectDelay = 1000;
      // heartbeat to keep connection alive
      setInterval(() => ws.readyState === 1 && ws.send("ping"), 25000);
    };

    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data);

      if (msg.type === "init") {
        feedItems = msg.recent || [];
        renderFeed();
        refreshStats();
        return;
      }

      if (msg.type === "mention") {
        liveCount++;
        liveEl.textContent = liveCount.toLocaleString();

        // Prepend to feed
        feedItems.unshift(msg);
        if (feedItems.length > 200) feedItems.pop();
        renderFeed();

        // Update leaderboard entry in place
        const existing = leaderboard.find(r => r.ticker === msg.ticker);
        if (existing) {
          existing.count++;
          leaderboard.sort((a, b) => b.count - a.count);
        } else {
          leaderboard.push({ ticker: msg.ticker, company: msg.company, count: 1 });
          leaderboard.sort((a, b) => b.count - a.count);
          if (leaderboard.length > 20) leaderboard.pop();
        }
        renderLeaderboard();

        // Refresh stats every 10 live events
        if (liveCount % 10 === 0) refreshStats();
      }
    };

    ws.onerror = () => setStatus("error");

    ws.onclose = () => {
      setStatus("error");
      setTimeout(() => {
        reconnectDelay = Math.min(reconnectDelay * 2, 30000);
        connect();
      }, reconnectDelay);
    };
  }

  // ── Time-ago refresh ──────────────────────────────────────────────────────
  setInterval(() => {
    // Re-render feed so timestamps stay fresh without a full fetch
    if (feedItems.length) renderFeed();
  }, 30000);

  // ── Window selector ───────────────────────────────────────────────────────
  windowSel.addEventListener("change", () => {
    windowHours = parseInt(windowSel.value, 10);
    leaderboard = [];
    refreshStats();
  });

  // ── Bootstrap ─────────────────────────────────────────────────────────────
  connect();
  // Periodic full refresh every 5 min
  setInterval(refreshStats, 5 * 60 * 1000);
})();
