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