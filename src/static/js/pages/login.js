(() => {
    "use strict";

    const form = document.getElementById("login-form");
    const submitButton = document.getElementById("submit-button");
    const message = document.getElementById("message");
    const tajikErrors = new Map([
        ["Login yoki parol noto‘g‘ri.", "Логин ё рамз нодуруст аст."],
        ["Tizimga kiring.", "Ба низом ворид шавед."],
        ["Hisob faol emas.", "Ҳисоб фаъол нест."],
        ["Воридшавӣ иҷро нашуд.", "Воридшавӣ иҷро нашуд."],
    ]);

    form.addEventListener("submit", async event => {
        event.preventDefault();
        message.textContent = "";
        submitButton.disabled = true;

        try {
            const response = await fetch("/auth/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({
                    username: form.elements.username.value.trim(),
                    password: form.elements.password.value,
                }),
            });
            const result = await response.json();
            if (!response.ok) {
                const detail = result.detail;
                const text = Array.isArray(detail)
                    ? detail.map(item => item.msg).join(" ")
                    : (detail || "Воридшавӣ иҷро нашуд.");
                message.textContent = tajikErrors.get(text) || text;
                return;
            }
            window.location.replace("/");
        } catch {
            message.textContent = "Ба сервер пайваст шудан нашуд.";
        } finally {
            submitButton.disabled = false;
        }
    });
})();
