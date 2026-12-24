document.addEventListener("DOMContentLoaded", () => {
    const goalInput = document.getElementById("goal-input");
    const goalCounter = document.getElementById("goal-counter");
    const generateButton = document.getElementById("generate-roadmap-btn");
    const result = document.getElementById("roadmap-result");
    const sourceSelect = document.getElementById("source-chat-session-select");
    const savedSelect = document.getElementById("saved-roadmap-select");
    const suggestions = document.querySelectorAll(".suggestion-item");
    const t = value => window.I18N?.t(value) || value;
    let activeGoal = "";
    let roadmapSessionId = null;
    let lastRoadmapPayload = null;
    let lastClarificationQuestion = null;

    function updateCounter() {
        goalCounter.textContent = `${goalInput.value.length} / 500`;
        generateButton.disabled = !goalInput.value.trim();
    }

    function element(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    }

    function showMessage(message) {
        lastRoadmapPayload = null;
        lastClarificationQuestion = null;
        result.replaceChildren(element("p", "roadmap-message", message));
        result.classList.add("is-visible");
        result.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    async function loadSessions() {
        try {
            while (sourceSelect.options.length > 1) sourceSelect.remove(1);
            while (savedSelect.options.length > 1) savedSelect.remove(1);
            const [chats, roadmaps] = await Promise.all([
                fetch("/api/v1/chat/sessions", { credentials: "same-origin" }).then(response => response.json()),
                fetch("/api/v1/roadmap/sessions", { credentials: "same-origin" }).then(response => response.json()),
            ]);
            chats.forEach(session => sourceSelect.add(new Option(session.title || "Chat", session.id)));
            roadmaps.forEach(session => savedSelect.add(new Option(session.title || "Roadmap", session.id)));
            if (roadmapSessionId) savedSelect.value = roadmapSessionId;
        } catch (error) {
            console.error("Could not load conversation history.", error);
        }
    }

    function showClarification(question, savedAnswer = "") {
        lastRoadmapPayload = null;
        lastClarificationQuestion = question;
        const language = window.I18N?.language || "tg";
        const labels = {
            tg: { title: "Саволи равшанкунанда", placeholder: "Ҷавобро нависед...", submit: "Ҷавоб додан" },
            ru: { title: "Уточняющий вопрос", placeholder: "Введите ответ...", submit: "Ответить" },
            en: { title: "Clarifying question", placeholder: "Write your answer...", submit: "Submit answer" },
        }[language];
        result.replaceChildren();
        const form = element("form", "roadmap-clarification-form");
        const input = element("textarea", "goal-input");
        input.rows = 2;
        input.maxLength = 1200;
        input.required = true;
        input.placeholder = labels.placeholder;
        input.value = savedAnswer;
        const submit = element("button", "primary-btn", labels.submit);
        submit.type = "submit";
        form.append(input, submit);
        form.addEventListener("submit", event => {
            event.preventDefault();
            const answer = input.value.trim();
            if (answer) requestRoadmap(answer);
        });
        result.append(element("h3", "clarification-title", labels.title), element("p", "clarification-question", question), form);
        result.classList.add("is-visible");
        result.scrollIntoView({ behavior: "smooth", block: "start" });
        input.focus();
    }

    function renderRoadmap(data) {
        lastRoadmapPayload = data;
        lastClarificationQuestion = null;
        const labels = {
            label: t("Нақша аз рӯи китобҳои мувофиқи китобхона"),
            title: t("Роҳи омӯзиш"),
            subtitle: t("Қадамҳо аз рӯи саҳифаҳои мувофиқи китоб тартиб дода шуданд."),
            step: t("Қадам"),
            pages: t("саҳ."),
            missing: t("Барои ин қадамҳо китобҳои мувофиқ ёфт нашуданд"),
        };
        result.replaceChildren();

        const header = element("div", "roadmap-result-header");
        const intro = element("div");
        intro.append(
            element("div", "result-label", labels.label),
            element("h3", "", `${data.direction} · ${labels.title}`),
            element("p", "", labels.subtitle),
        );
        header.append(intro);
        result.append(header);

        const timeline = element("div", "roadmap-timeline");
        data.steps.forEach((step, index) => {
            const item = element("div", "timeline-item");
            const content = element("div", "timeline-content");
            content.append(
                element("div", "timeline-top", `${labels.step} ${index + 1}`),
                element("h4", "", step.title),
                element("p", "", step.description),
            );
            const books = element("div", "timeline-books");
            step.books.forEach(book => {
                const chip = element("span", "book-chip");
                chip.append(element("span", "book-title", book.title));
                if (book.pages.length) {
                    const pageInfo = element("span", "book-pages");
                    pageInfo.append(element("span", "page-label", labels.pages), document.createTextNode(` ${book.pages.join(", ")}`));
                    chip.append(pageInfo);
                }
                books.append(chip);
            });
            content.append(books);
            item.append(element("div", "timeline-marker", String(index + 1)), content);
            timeline.append(item);
        });
        result.append(timeline);
        if (data.unavailable_steps?.length) {
            result.append(element("p", "roadmap-message", `${labels.missing}: ${data.unavailable_steps.join(", ")}.`));
        }
        result.classList.add("is-visible");
        result.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    async function requestRoadmap(answer = null) {
        generateButton.disabled = true;
        generateButton.textContent = t("Тартиб додани нақша...");
        showMessage(t("Таърихи чат ва китобҳои мувофиқ баррасӣ мешаванд..."));
        try {
            const response = await fetch("/api/v1/roadmap", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify(answer !== null
                    ? { roadmap_session_id: roadmapSessionId, answer }
                    : { goal: activeGoal, source_chat_session_id: sourceSelect.value || null }),
            });
            const data = await response.json();
            if (response.status === 401) return window.location.assign("/login");
            if (!response.ok) throw new Error(data.detail || t("Нақша тайёр нашуд."));
            roadmapSessionId = data.roadmap_session_id;
            await loadSessions();
            if (data.status === "clarification") return showClarification(data.question);
            if (data.status === "no_books") return showMessage(data.message);
            if (data.status !== "ready") throw new Error(t("Ҷавоби AI интизоршуда набуд."));
            renderRoadmap(data);
        } catch (error) {
            showMessage(`${t("Хато:")} ${error.message}`);
        } finally {
            generateButton.disabled = false;
            generateButton.textContent = t("Нақша тартиб додан");
        }
    }

    savedSelect.addEventListener("change", async () => {
        const sessionId = savedSelect.value;
        if (!sessionId) {
            roadmapSessionId = null;
            result.classList.remove("is-visible");
            return;
        }
        try {
            const response = await fetch(`/api/v1/roadmap/sessions/${sessionId}/messages`, { credentials: "same-origin" });
            const messages = await response.json();
            if (!response.ok) throw new Error(messages.detail || t("Таърих бор нашуд."));
            roadmapSessionId = sessionId;
            const originalGoal = messages.find(message => message.role === "user");
            if (originalGoal) {
                activeGoal = originalGoal.content;
                goalInput.value = activeGoal;
                updateCounter();
            }
            const latest = [...messages].reverse().find(message => message.role === "assistant" && message.payload);
            if (!latest) return showMessage(t("Натиҷаи ин нақша ҳанӯз сабт нашудааст."));
            const data = { ...latest.payload, roadmap_session_id: sessionId };
            if (data.status === "clarification") showClarification(data.question);
            else if (data.status === "no_books") showMessage(data.message);
            else if (data.status === "ready") renderRoadmap(data);
        } catch (error) {
            showMessage(`${t("Хато:")} ${error.message}`);
        }
    });

    window.addEventListener("ui-language-change", () => {
        if (lastRoadmapPayload) renderRoadmap(lastRoadmapPayload);
        else if (lastClarificationQuestion) {
            const answer = result.querySelector(".roadmap-clarification-form textarea")?.value || "";
            showClarification(lastClarificationQuestion, answer);
        }
    });

    goalInput.addEventListener("input", updateCounter);
    suggestions.forEach(item => item.addEventListener("click", () => {
        const language = window.I18N?.language || "tg";
        const suffix = language[0].toUpperCase() + language.slice(1);
        goalInput.value = item.dataset[`goal${suffix}`] || item.dataset.goalTg;
        updateCounter();
        goalInput.focus();
    }));
    generateButton.addEventListener("click", () => {
        activeGoal = goalInput.value.trim();
        if (!activeGoal) return;
        roadmapSessionId = null;
        savedSelect.value = "";
        requestRoadmap();
    });

    loadSessions();
    updateCounter();
});
