(() => {
  const dateElement = document.getElementById("today-date");
  const yearElement = document.getElementById("year");
  const menuButton = document.querySelector(".menu-toggle");
  const navigation = document.getElementById("global-nav");

  if (dateElement) {
    const now = new Date();
    const japanDate = new Intl.DateTimeFormat("ja-JP", {
      timeZone: "Asia/Tokyo",
      year: "numeric",
      month: "long",
      day: "numeric",
      weekday: "long"
    }).format(now);
    dateElement.textContent = japanDate;
  }

  if (yearElement) yearElement.textContent = String(new Date().getFullYear());

  if (menuButton && navigation) {
    menuButton.addEventListener("click", () => {
      const isOpen = navigation.classList.toggle("open");
      menuButton.setAttribute("aria-expanded", String(isOpen));
    });

    navigation.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        navigation.classList.remove("open");
        menuButton.setAttribute("aria-expanded", "false");
      });
    });
  }
})();