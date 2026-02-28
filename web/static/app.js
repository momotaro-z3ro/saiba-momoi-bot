const revealEls = document.querySelectorAll("[data-reveal]");

const revealNow = () => {
  revealEls.forEach((el, index) => {
    setTimeout(() => {
      el.classList.add("is-visible");
    }, index * 120);
  });
};

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", revealNow);
} else {
  revealNow();
}
