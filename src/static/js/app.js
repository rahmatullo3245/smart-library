(() => {
    "use strict";

    const sidebar = document.getElementById("app-sidebar");
    const menuButton = document.getElementById("mobile-menu-btn");

    menuButton?.addEventListener("click", () => {
        const isOpen = sidebar.classList.toggle("is-open");
        menuButton.setAttribute("aria-expanded", String(isOpen));
    });

    document.addEventListener("click", event => {
        if (window.innerWidth > 760 || !sidebar?.classList.contains("is-open")) return;
        if (!sidebar.contains(event.target) && !menuButton?.contains(event.target)) sidebar.classList.remove("is-open");
    });

    async function loadProfile() {
        try {
            const response = await fetch("/auth/me", { credentials: "same-origin" });
            if (!response.ok) return;
            const { user } = await response.json();
            const firstName = user.fullname.trim().split(/\s+/)[0];
            ["sidebar-user-name", "header-user-name", "welcome-name"].forEach(id => {
                const element = document.getElementById(id);
                if (element) element.textContent = firstName;
            });
            ["sidebar-user-id", "header-user-id"].forEach(id => {
                const element = document.getElementById(id);
                if (element) element.textContent = `ID: ${user.id}`;
            });
            const studentId = document.getElementById("student-id");
            if (studentId) studentId.textContent = String(user.id);
            const fullName = document.getElementById("student-fullname");
            if (fullName) fullName.textContent = user.fullname;
        } catch (error) {
            console.warn("Profile details could not be loaded.", error);
        }
    }

    document.addEventListener("DOMContentLoaded", loadProfile);
})();
