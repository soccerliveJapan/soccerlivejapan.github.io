(() => {
  const dateElement = document.getElementById("today-date");
  const yearElement = document.getElementById("year");
  const menuButton = document.querySelector(".menu-toggle");
  const navigation = document.getElementById("global-nav");

  if (dateElement) {
    const japanDate = new Intl.DateTimeFormat("ja-JP", {
      timeZone: "Asia/Tokyo",
      year: "numeric",
      month: "long",
      day: "numeric",
      weekday: "long"
    }).format(new Date());
    dateElement.textContent = japanDate;
  }

  if (yearElement) yearElement.textContent = String(new Date().getFullYear());
  if (!menuButton || !navigation) return;

  const isMobileMenu = () => window.matchMedia("(max-width: 980px)").matches;
  const setMenuOpen = (open) => {
    const shouldOpen = Boolean(open) && isMobileMenu();
    navigation.classList.toggle("open", shouldOpen);
    menuButton.setAttribute("aria-expanded", String(shouldOpen));
  };

  menuButton.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    setMenuOpen(menuButton.getAttribute("aria-expanded") !== "true");
  });

  navigation.addEventListener("click", (event) => {
    if (event.target.closest("a")) setMenuOpen(false);
  });

  document.addEventListener("click", (event) => {
    if (!navigation.contains(event.target) && !menuButton.contains(event.target)) {
      setMenuOpen(false);
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && menuButton.getAttribute("aria-expanded") === "true") {
      setMenuOpen(false);
      menuButton.focus();
    }
  });

  window.addEventListener("resize", () => {
    if (!isMobileMenu()) setMenuOpen(false);
  });
})();