(() => {
  const toggle = document.querySelector(".menu-toggle");
  const nav = document.querySelector(".primary-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", () => {
      const open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "メニューを閉じる" : "メニューを開く");
    });
    nav.querySelectorAll("a").forEach(link => link.addEventListener("click", () => {
      nav.classList.remove("open");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "メニューを開く");
    }));
  }

  const date = document.getElementById("today-date");
  if (date) {
    const now = new Date();
    const jpDate = new Intl.DateTimeFormat("ja-JP", {
      timeZone: "Asia/Tokyo", year: "numeric", month: "long", day: "numeric", weekday: "short"
    }).format(now);
    date.textContent = jpDate + " の試合";
  }

  const dateInput = document.getElementById("match-date");
  const resultDate = document.getElementById("result-date");
  const todayJst = new Intl.DateTimeFormat("en-CA", {timeZone:"Asia/Tokyo",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date());
  if (dateInput) dateInput.value = todayJst;
  if (resultDate) resultDate.value = todayJst;


  async function loadOfficialMatches() {
    const matchList = document.getElementById("match-list");
    const resultList = document.getElementById("result-list");
    if (!matchList && !resultList) return;
    const matchDate = document.getElementById("match-date");
    const resultDate = document.getElementById("result-date");
    const matchLeague = document.getElementById("league-filter");
    const resultLeague = document.getElementById("result-league-filter");
    const updated = document.querySelector("[data-collection-updated]");
    const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
    const jstDay = value => {
      if (!value) return "";
      return new Intl.DateTimeFormat("en-CA", {timeZone:"Asia/Tokyo",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(value));
    };
    const draw = (target, rows, kind) => {
      if (!target) return;
      if (!rows.length) {
        target.innerHTML = '<div class="match-empty"><span class="empty-ball">'+(kind==="results"?"🏆":"⚽")+'</span><h2>'+(kind==="results"?"この日付の確定結果はありません":"この日付の確認済み日程はありません")+'</h2><p>未確認の試合情報や途中経過は掲載していません。日付を変更するか、大会公式サイトをご確認ください。</p></div>';
        return;
      }
      const leagueClass = name => {
        const value = String(name || "").toLowerCase();
        if (value.includes("プレミア")) return "premier";
        if (value.includes("ラ・リーガ") || value.includes("laliga")) return "laliga";
        if (value.includes("セリエ")) return "serie";
        if (value.includes("ブンデス")) return "bundes";
        if (value.includes("リーグ・アン") || value.includes("ligue")) return "ligue";
        if (value.includes("jリーグ")) return "jleague";
        if (value.includes("チャンピオンズ")) return "ucl";
        return "other";
      };
      const groups = new Map();
      rows.forEach(item => {
        const name = item.competition || "大会名未確認";
        if (!groups.has(name)) groups.set(name, []);
        groups.get(name).push(item);
      });
      target.innerHTML = [...groups.entries()].map(([name, games]) => {
        const cls = leagueClass(name);
        const cards = games.map(item => {
          const final = item.status === "finished" && Number.isInteger(item.home_score) && Number.isInteger(item.away_score);
          const time = new Intl.DateTimeFormat("ja-JP",{timeZone:"Asia/Tokyo",hour:"2-digit",minute:"2-digit"}).format(new Date(item.kickoff_jst));
          const score = final ? '<strong class="match-score">'+item.home_score+' - '+item.away_score+'</strong>' : '<span class="match-time">'+time+'</span>';
          return '<article class="data-match"><div class="data-match-league">'+esc(name)+'</div><div class="data-match-teams"><strong>'+esc(item.home)+'</strong><span class="match-vs">'+(final?"FT":"VS")+'</span><strong>'+esc(item.away)+'</strong></div>'+score+'<a class="official-source-link" href="'+esc(item.official_url)+'" target="_blank" rel="noopener noreferrer">公式情報 ↗</a></article>';
        }).join("");
        return '<section class="league-match-box league-box-'+cls+'"><h3 class="league-match-title"><span class="league-color-dot"></span>'+esc(name)+'<small>'+games.length+' 試合</small></h3><div class="league-match-items">'+cards+'</div></section>';
      }).join("");
    };
    try {
      const response = await fetch("data/matches.json", {cache:"no-store"});
      if (!response.ok) throw new Error("match data unavailable");
      const payload = await response.json();
      const records = Array.isArray(payload.matches) ? payload.matches : [];
      const sorted = records.filter(item => item && ["scheduled","finished"].includes(item.status) && item.home && item.away && item.kickoff_jst);
      const updateText = payload.updated_at_jst ? new Date(payload.updated_at_jst).toLocaleString("ja-JP",{timeZone:"Asia/Tokyo"}) : "未更新";
      if (updated) updated.textContent = "最終更新："+updateText+"（日本時間）";
      const renderMatches = () => {
        const day = matchDate?.value || todayJst;
        const league = matchLeague?.value || "";
        const rows = sorted.filter(item => item.status === "scheduled" && jstDay(item.kickoff_jst) === day && (!league || item.competition === league));
        draw(matchList, rows, "matches");
      };
      const renderResults = () => {
        const day = resultDate?.value || todayJst;
        const league = resultLeague?.value || "";
        const rows = sorted.filter(item => item.status === "finished" && Number.isInteger(item.home_score) && Number.isInteger(item.away_score) && jstDay(item.kickoff_jst) === day && (!league || (league === "Jリーグ" ? item.competition.includes("Jリーグ") : !item.competition.includes("Jリーグ"))));
        draw(resultList, rows, "results");
      };
      matchDate?.addEventListener("change", renderMatches);
      matchLeague?.addEventListener("change", renderMatches);
      resultDate?.addEventListener("change", renderResults);
      resultLeague?.addEventListener("change", renderResults);
      renderMatches();
      renderResults();
    } catch (error) {
      const message = '<div class="match-empty"><span class="empty-ball">⚠</span><h2>試合データを読み込めませんでした</h2><p>前回確認済みデータを保持する仕組みで更新しています。しばらくしてから再読み込みしてください。</p></div>';
      if (matchList) matchList.innerHTML = message;
      if (resultList) resultList.innerHTML = message;
    }
  }
  loadOfficialMatches();

  const form = document.querySelector(".search-form");
  const input = document.getElementById("site-search");
  const feedback = document.getElementById("search-feedback");
  if (form && input && feedback) {
    form.addEventListener("submit", event => {
      event.preventDefault();
      const query = input.value.trim().toLocaleLowerCase("ja");
      if (!query) {
        feedback.textContent = "チーム名または大会名を入力してください。";
        input.focus();
        return;
      }
      const targets = [...document.querySelectorAll(".league-card, .info-card, .service-item")];
      const matches = targets.filter(item => item.textContent.toLocaleLowerCase("ja").includes(query));
      targets.forEach(item => item.classList.remove("search-match"));
      if (matches.length) {
        matches.forEach(item => item.classList.add("search-match"));
        feedback.textContent = matches.length + " 件の関連情報が見つかりました。";
        matches[0].scrollIntoView({behavior:"smooth", block:"center"});
      } else {
        feedback.textContent = "該当する項目はまだありません。別のキーワードで検索してください。";
      }
    });
    input.addEventListener("input", () => {
      if (!input.value.trim()) {
        feedback.textContent = "";
        document.querySelectorAll(".search-match").forEach(item => item.classList.remove("search-match"));
      }
    });
  }
})();