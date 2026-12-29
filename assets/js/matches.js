(() => {
  const dataUrl = "./data/matches.json";
  const aliases = {
    premier: ["premier", "premier league", "プレミアリーグ", "england premier league"],
    laliga: ["laliga", "la liga", "ラ・リーガ", "スペイン"],
    "serie-a": ["serie a", "セリエ a", "セリエa", "イタリア"],
    bundesliga: ["bundesliga", "ブンデスリーガ", "ドイツ"],
    "ligue-1": ["ligue 1", "リーグ・アン", "リーグアン", "フランス"],
    championship: ["championship", "チャンピオンシップ", "efl championship"],
    eredivisie: ["eredivisie", "エールディヴィジ", "オランダ"],
    "primeira-liga": ["primeira liga", "プリメイラ・リーガ", "ポルトガル"],
    j1: ["j1", "j1 league", "j1リーグ", "jリーグ j1"],
    j2: ["j2", "j2 league", "j2リーグ", "jリーグ j2"],
    j3: ["j3", "j3 league", "j3リーグ", "jリーグ j3"],
    "champions-league": ["champions league", "uefa champions league", "チャンピオンズリーグ"],
    "europa-league": ["europa league", "uefa europa league", "ヨーロッパリーグ"],
    "conference-league": ["conference league", "uefa conference league", "カンファレンスリーグ"],
    mls: ["mls", "major league soccer"]
  };
  const labels = {
    premier: "プレミアリーグ", laliga: "ラ・リーガ", "serie-a": "セリエ A",
    bundesliga: "ブンデスリーガ", "ligue-1": "リーグ・アン",
    championship: "EFLチャンピオンシップ", eredivisie: "エールディヴィジ",
    "primeira-liga": "プリメイラ・リーガ",
    j1: "J1リーグ", j2: "J2リーグ", j3: "J3リーグ",
    "champions-league": "UEFAチャンピオンズリーグ",
    "europa-league": "UEFAヨーロッパリーグ",
    "conference-league": "UEFAカンファレンスリーグ", mls: "MLS"
  };
  const normalize = (value) => String(value || "").toLowerCase().replace(/[\s　_-]/g, "");
  const matchLeague = (match, key) => {
    const league = normalize(match.league);
    return (aliases[key] || []).some((name) => league.includes(normalize(name)));
  };
  const formatDate = (value) => {
    const raw = String(value || "");
    if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
      const dateOnly = new Date(raw + "T00:00:00+09:00");
      return new Intl.DateTimeFormat("ja-JP", {
        timeZone: "Asia/Tokyo", year: "numeric", month: "2-digit",
        day: "2-digit", weekday: "short"
      }).format(dateOnly) + "（時間未定）";
    }
    const date = new Date(raw);
    if (Number.isNaN(date.getTime())) return raw || "日時未定";
    return new Intl.DateTimeFormat("ja-JP", {
      timeZone: "Asia/Tokyo", year: "numeric", month: "2-digit",
      day: "2-digit", weekday: "short", hour: "2-digit", minute: "2-digit"
    }).format(date);
  };
  const card = (match) => {
    const finished = match.status === "finished" && match.score;
    const status = finished ? "試合終了" : "試合前";
    return `<article class="match-card">
      <div class="match-meta"><span>${escapeHtml(match.league || "リーグ未分類")}</span><time>${escapeHtml(formatDate(match.kickoff))}</time></div>
      <div class="match-teams"><strong>${escapeHtml(match.home)}</strong><span class="match-score">${finished ? escapeHtml(match.score) : "vs"}</span><strong>${escapeHtml(match.away)}</strong></div>
      <div class="match-status">${status}</div>
    </article>`;
  };
  const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
  const render = (container, matches, key) => {
    const filtered = key && key !== "all" ? matches.filter((item) => matchLeague(item, key)) : matches;
    filtered.sort((a, b) => String(a.kickoff).localeCompare(String(b.kickoff)));
    if (!filtered.length) {
      container.innerHTML = '<div class="empty-state"><span class="empty-icon" aria-hidden="true">⚽</span><h3>掲載できる試合情報はありません</h3><p>データ提供元の確認・収集が完了すると、ここに日程と最終結果が表示されます。進行中のスコアは表示しません。</p></div>';
      return;
    }
    container.innerHTML = filtered.map(card).join("");
  };
  const homeContainer = document.getElementById("home-match-list");
  const leagueContainer = document.getElementById("league-match-list");
  if (!homeContainer && !leagueContainer) return;
  fetch(dataUrl, { cache: "no-cache" })
    .then((response) => { if (!response.ok) throw new Error("match data unavailable"); return response.json(); })
    .then((payload) => {
      const matches = Array.isArray(payload.matches) ? payload.matches.filter((item) =>
        item && item.home && item.away && item.kickoff && ["scheduled", "finished"].includes(item.status)
      ) : [];
      if (homeContainer) {
        const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tokyo" }).format(new Date());
        const todayMatches = matches.filter((item) => String(item.kickoff).slice(0, 10) === today);
        render(homeContainer, todayMatches, "all");
      }
      if (leagueContainer) {
        const filter = document.getElementById("match-filter");
        const heading = document.getElementById("match-heading");
        const initial = new URLSearchParams(location.search).get("league") || "all";
        if (filter && [...filter.options].some((option) => option.value === initial)) filter.value = initial;
        const update = () => {
          const key = filter ? filter.value : "all";
          if (heading) heading.textContent = key === "all" ? "全リーグの試合" : (labels[key] || "リーグ別の試合");
          render(leagueContainer, matches, key);
        };
        if (filter) filter.addEventListener("change", update);
        document.querySelectorAll("[data-league]").forEach((link) => link.addEventListener("click", () => {
          if (filter) filter.value = link.dataset.league;
          update();
        }));
        update();
      }
    })
    .catch(() => {
      [homeContainer, leagueContainer].filter(Boolean).forEach((container) => {
        container.innerHTML = '<div class="empty-state"><h3>試合データを読み込めませんでした</h3><p>時間をおいて再度アクセスしてください。</p></div>';
      });
    });
})();