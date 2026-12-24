(() => {
    "use strict";

    const t = value => window.I18N?.t(value) || value;
    const element = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined) node.textContent = text;
        return node;
    };

    function renderTotals(totals) {
        const values = {
            "stat-chat-questions": totals.chat_questions,
            "stat-quiz-attempts": totals.quiz_attempts,
            "stat-completed-quizzes": totals.completed_quizzes,
            "stat-quiz-answers": totals.quiz_answers,
            "stat-roadmaps": totals.roadmaps,
            "stat-ready-roadmaps": totals.ready_roadmaps,
        };
        Object.entries(values).forEach(([id, value]) => {
            const node = document.getElementById(id);
            if (node) node.textContent = new Intl.NumberFormat().format(value ?? 0);
        });
    }

    function renderActivity(activity) {
        const chart = document.getElementById("activity-chart");
        chart.replaceChildren();
        if (!activity.length) return;

        const max = Math.max(1, ...activity.map(item => item.count));
        const locale = { tg: "tg-TJ", ru: "ru-RU", en: "en-US" }[window.I18N?.language] || "tg-TJ";
        activity.forEach((item, index) => {
            const column = element("div", "activity-month");
            const count = element("span", "activity-count", String(item.count));
            const track = element("div", "activity-bar-track");
            const bar = element("div", `activity-bar${index === activity.length - 1 ? " current" : ""}`);
            bar.style.height = `${item.count ? Math.max(7, (item.count / max) * 100) : 3}%`;
            bar.setAttribute("aria-label", `${item.count}`);
            track.append(bar);
            const date = new Date(`${item.month}-01T00:00:00`);
            const label = element("span", "activity-month-label", new Intl.DateTimeFormat(locale, { month: "short" }).format(date));
            column.append(count, track, label);
            chart.append(column);
        });
    }

    function renderQuizzes(quizzes) {
        const list = document.getElementById("recent-quizzes");
        list.replaceChildren();
        if (!quizzes.length) {
            list.append(element("p", "statistics-empty", t("Ҳоло санҷиши сабтшуда нест.")));
            return;
        }
        quizzes.forEach(quiz => {
            const row = element("article", "quiz-result-item");
            const icon = element("span", "quiz-result-icon");
            icon.innerHTML = '<svg class="icon" aria-hidden="true"><use href="#icon-book"/></svg>';
            const info = element("div", "quiz-result-info");
            info.append(
                element("strong", "", quiz.book_title || t("Китоб")),
                element("span", "", `${quiz.answer_count} / ${quiz.question_count} ${t("ҷавоб")}`),
            );
            const status = quiz.status === "completed" ? t("Анҷом ёфт") : t("Ҷараён дорад");
            row.append(icon, info, element("span", `quiz-status${quiz.status === "completed" ? " complete" : ""}`, status));
            list.append(row);
        });
    }

    function renderRoadmaps(roadmaps) {
        const list = document.getElementById("roadmap-list");
        list.replaceChildren();
        if (!roadmaps.length) {
            list.append(element("p", "statistics-empty", t("Ҳоло нақшаи омӯзишӣ сабт нашудааст.")));
            return;
        }
        const statusLabels = {
            ready: t("Омода"),
            no_books: t("Китоби мувофиқ ёфт нашуд"),
            clarification: t("Интизори ҷавоб"),
            in_progress: t("Ҷараён дорад"),
        };
        roadmaps.forEach(plan => {
            const row = element("article", "roadmap-list-item");
            const copy = element("div", "roadmap-list-copy");
            copy.append(
                element("strong", "", plan.direction || t("Нақшаи омӯзишӣ")),
                element("span", "", plan.status === "ready" ? `${plan.step_count} ${t("марҳила")}` : (statusLabels[plan.status] || t("Ҷараён дорад"))),
            );
            row.append(copy, element("span", `roadmap-status${plan.status === "ready" ? " ready" : ""}`, statusLabels[plan.status] || t("Ҷараён дорад")));
            list.append(row);
        });
    }

    async function loadStatistics() {
        const page = document.getElementById("statistics-page");
        const state = document.getElementById("statistics-state");
        try {
            const response = await fetch("/api/v1/statistics", { credentials: "same-origin", headers: { Accept: "application/json" } });
            if (!response.ok) throw new Error(`Statistics request failed (${response.status})`);
            const data = await response.json();
            renderTotals(data.totals || {});
            renderActivity(data.activity || []);
            renderQuizzes(data.recent_quizzes || []);
            renderRoadmaps(data.roadmaps || []);
            state.hidden = true;
        } catch (error) {
            console.error("Could not load statistics.", error);
            state.textContent = t("Омори омӯзиш бор нашуд. Саҳифаро аз нав бор кунед.");
            state.classList.add("is-error");
        } finally {
            page.setAttribute("aria-busy", "false");
        }
    }

    document.addEventListener("DOMContentLoaded", loadStatistics, { once: true });
    window.addEventListener("ui-language-change", loadStatistics);
})();
