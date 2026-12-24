const searchInput = document.getElementById("book-search-input");
const booksGrid = document.getElementById("books-grid");
const emptyState = document.getElementById("books-empty");
const bookCount = document.querySelector(".book-count");
const pageLabel = document.getElementById("books-page-label");
const previousButton = document.getElementById("books-prev");
const nextButton = document.getElementById("books-next");
const selectedBook = document.getElementById("selected-book");
const selectedBookTitle = document.getElementById("selected-book-title");
const startButton = document.getElementById("start-quiz-btn");
const quizPanel = document.getElementById("quiz-live-panel");
const quizTitle = document.getElementById("quiz-live-title");
const quizStatus = document.getElementById("quiz-live-status");
const dialog = document.getElementById("quiz-dialog");
const answerForm = document.getElementById("quiz-answer-form");
const answerInput = document.getElementById("quiz-answer-input");
const submitButton = document.getElementById("submit-quiz-btn");
const finishButton = document.getElementById("finish-quiz-btn");
const stopButton = document.getElementById("stop-quiz-btn");
const languageSelect = document.getElementById("quiz-language");
const t = value => window.I18N?.t(value) || value;
let selectedBookId = null;
let currentQuizId = null;
let currentPage = 1;
let pageHasMore = false;
let searchTimer = null;

if (window.I18N && [...languageSelect.options].some(option => option.value === window.I18N.language)) {
    languageSelect.value = window.I18N.language;
}

async function loadBooks(page = 1) {
    currentPage = page;
    const query = searchInput.value.trim();
    const params = new URLSearchParams({ q: query, page: String(page), page_size: "12" });
    try {
        const response = await fetch(`/api/v1/quiz/books?${params}`, { credentials: "same-origin" });
        const data = await response.json();
        if (response.status === 401) return window.location.assign("/login");
        if (!response.ok) throw new Error(data.detail || t("Китобларни юклашда хато."));
        renderBooks(data.items);
        bookCount.textContent = `${data.total} ${t("китоб")}`;
        pageHasMore = data.has_more;
        pageLabel.textContent = `${t("Саҳифаи")} ${data.total ? data.page : 0}`;
        previousButton.disabled = data.page <= 1;
        nextButton.disabled = !data.has_more;
        if (!data.items.length) {
            emptyState.querySelector("strong").textContent = t(query ? "Китоб ёфт нашуд" : "Ҳозирча китоб йўқ");
            emptyState.querySelector("span").textContent = query
                ? t("Номни бошқача ёзиб кўринг.")
                : t("Китоблар импорт қилингач шу ерда кўринади.");
            emptyState.hidden = false;
        } else {
            emptyState.hidden = true;
        }
    } catch (error) {
        emptyState.hidden = false;
        emptyState.querySelector("strong").textContent = `${t("Хато:")} ${error.message}`;
    }
}

function renderBooks(books) {
    booksGrid.querySelectorAll(".book-card").forEach(card => card.remove());
    books.forEach(book => {
        const card = document.createElement("button");
        card.type = "button";
        card.className = "book-card";
        card.dataset.bookId = book.id;
        card.dataset.bookTitle = book.title;
        const cover = document.createElement("div");
        cover.className = "book-cover";
        cover.innerHTML = '<svg class="icon" aria-hidden="true"><use href="#icon-book-open"></use></svg>';
        const info = document.createElement("div");
        info.className = "book-info";
        const title = document.createElement("strong");
        title.textContent = book.title;
        const detail = document.createElement("small");
        detail.className = "book-page-meta";
        detail.append(document.createTextNode(`${book.total_pages || "—"} `), document.createElement("span"));
        detail.lastElementChild.textContent = t("саҳ.");
        info.append(title, detail);
        const check = document.createElement("div");
        check.className = "book-check";
        check.textContent = "✓";
        card.append(cover, info, check);
        card.addEventListener("click", () => selectBook(card));
        booksGrid.insertBefore(card, emptyState);
    });
}

function selectBook(card) {
    booksGrid.querySelectorAll(".book-card").forEach(item => item.classList.remove("selected"));
    card.classList.add("selected");
    selectedBookId = Number(card.dataset.bookId);
    selectedBookTitle.textContent = card.dataset.bookTitle;
    selectedBook.hidden = false;
    startButton.disabled = false;
}

function clearBookSelection() {
    booksGrid.querySelectorAll(".book-card").forEach(item => item.classList.remove("selected"));
    selectedBookId = null;
    selectedBook.hidden = true;
    startButton.disabled = true;
}

searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    clearBookSelection();
    searchTimer = setTimeout(() => loadBooks(1), 300);
});
previousButton.addEventListener("click", () => {
    if (currentPage > 1) loadBooks(currentPage - 1);
});
nextButton.addEventListener("click", () => {
    if (pageHasMore) loadBooks(currentPage + 1);
});
document.getElementById("change-book-btn").addEventListener("click", clearBookSelection);

async function startQuiz() {
    if (!selectedBookId || startButton.disabled) return;
    startButton.disabled = true;
    startButton.textContent = t("Суҳбат тайёрланмоқда...");
    quizPanel.hidden = false;
    dialog.replaceChildren();
    answerInput.value = "";
    answerForm.hidden = true;
    stopButton.hidden = true;
    finishButton.hidden = true;
    quizTitle.textContent = selectedBookTitle.textContent;
    quizStatus.textContent = t("Китобдан биринчи савол тайёрланяпти...");
    quizPanel.scrollIntoView({ behavior: "smooth", block: "start" });
    try {
        const response = await fetch("/api/v1/quiz/start", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({
                book_id: selectedBookId,
                question_count: 5,
                language: languageSelect.value,
            }),
        });
        const data = await response.json();
        if (response.status === 401) return window.location.assign("/login");
        if (!response.ok) throw new Error(data.detail || t("Суҳбатни бошлаб бўлмади."));
        currentQuizId = data.quiz_id;
        quizTitle.textContent = data.book_title;
        quizStatus.textContent = t(`Саволи ${data.question_number} аз ${data.total_questions}`);
        addMessage("assistant", data.question, data.sources);
        answerForm.hidden = false;
        stopButton.hidden = false;
        answerInput.focus();
    } catch (error) {
        quizStatus.textContent = `${t("Хато:")} ${error.message}`;
        startButton.disabled = false;
    } finally {
        startButton.textContent = t("Суҳбатро оғоз кунед");
    }
}

function addMessage(role, content, sources = []) {
    const row = document.createElement("div");
    row.className = `quiz-message ${role === "user" ? "quiz-message-user" : "quiz-message-ai"}`;
    const bubble = document.createElement("div");
    bubble.className = "quiz-message-bubble";
    bubble.textContent = content;
    row.appendChild(bubble);
    if (sources.length) {
        const sourceLine = document.createElement("small");
        sourceLine.className = "quiz-message-source";
        sourceLine.textContent = `${t("Манба")}: ` + sources.map(source =>
            `${source.title}${source.page_number ? ` · ${t("саҳ.")} ${source.page_number}` : ""}`
        ).join("; ");
        row.appendChild(sourceLine);
    }
    dialog.appendChild(row);
    dialog.scrollTop = dialog.scrollHeight;
}

answerForm.addEventListener("submit", async event => {
    event.preventDefault();
    const answer = answerInput.value.trim();
    if (!answer || !currentQuizId || submitButton.disabled) return;
    addMessage("user", answer);
    submitButton.disabled = true;
    stopButton.disabled = true;
    submitButton.textContent = t("Жавоб таҳлил қилинмоқда...");
    quizStatus.textContent = t("AI жавобингизни китоб матнига солиштирмоқда...");
    try {
        const response = await fetch(`/api/v1/quiz/${currentQuizId}/answer`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({ answer }),
        });
        const data = await response.json();
        if (response.status === 401) return window.location.assign("/login");
        if (!response.ok) throw new Error(data.detail || t("Жавоб таҳлил қилинмади."));
        answerInput.value = "";
        let assistantText = data.reply;
        if (data.next_question) assistantText += `\n\n${data.next_question}`;
        addMessage("assistant", assistantText, data.sources);
        if (data.finished) {
            quizStatus.textContent = t("Суҳбат якунланди — таҳлил тайёр.");
            answerForm.hidden = true;
            stopButton.hidden = true;
            finishButton.hidden = false;
            currentQuizId = null;
        } else {
            quizStatus.textContent = t(`Саволи ${data.question_number + 1} аз ${data.total_questions}`);
            answerInput.focus();
        }
    } catch (error) {
        addMessage("assistant", `${t("Хато:")} ${error.message}`);
        quizStatus.textContent = t("Жавобни қайта юбориб кўришингиз мумкин.");
    } finally {
        submitButton.disabled = false;
        stopButton.disabled = false;
        submitButton.textContent = t("Фиристодани ҷавоб");
    }
});

async function stopQuiz() {
    if (!currentQuizId) return;
    stopButton.disabled = true;
    stopButton.textContent = t("Якуний фикр тайёрланяпти...");
    quizStatus.textContent = t("Жавобларингиз асосида қисқа хулоса тайёрланмоқда...");
    try {
        const response = await fetch(`/api/v1/quiz/${currentQuizId}/finish`, {
            method: "POST",
            credentials: "same-origin",
        });
        const data = await response.json();
        if (response.status === 401) return window.location.assign("/login");
        if (!response.ok) throw new Error(data.detail || t("Суҳбатни якунлаб бўлмади."));
        addMessage("assistant", data.reply, data.sources);
        answerForm.hidden = true;
        stopButton.hidden = true;
        finishButton.hidden = false;
        quizStatus.textContent = t("Суҳбат якунланди — хулоса тайёр.");
        currentQuizId = null;
    } catch (error) {
        quizStatus.textContent = `${t("Хато:")} ${error.message}`;
    } finally {
        stopButton.disabled = false;
        stopButton.textContent = t("Суҳбатни шу ерда якунлаш");
    }
}

stopButton.addEventListener("click", stopQuiz);
document.getElementById("restart-quiz-btn").addEventListener("click", () => {
    if (currentQuizId) return stopQuiz();
    quizPanel.hidden = true;
    clearBookSelection();
});
finishButton.addEventListener("click", () => {
    quizPanel.hidden = true;
    currentQuizId = null;
    clearBookSelection();
});
startButton.addEventListener("click", startQuiz);
