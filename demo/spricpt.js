
// Mobile Navbar Toggle
const nav = document.querySelector("nav");
const menu = document.querySelector("nav ul");

// Create menu button
const menuBtn = document.createElement("button");
menuBtn.innerHTML = "☰";
menuBtn.classList.add("menu-btn");

nav.appendChild(menuBtn);

menuBtn.addEventListener("click", () => {
    menu.classList.toggle("active");
});

// Close menu after clicking a link
document.querySelectorAll("nav ul a").forEach(link => {
    link.addEventListener("click", () => {
        menu.classList.remove("active");
    });
});

// Contact button message
const contactBtn = document.querySelector("#contact .btn");

contactBtn.addEventListener("click", () => {
    alert("Thanks for reaching out!");
});

// Welcome message in console
console.log("Welcome to My Portfolio Website!");
