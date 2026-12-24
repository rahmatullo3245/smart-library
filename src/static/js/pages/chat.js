const chatInput = document.getElementById("chat-input");
const sendButton = document.getElementById("send-message-btn");
const characterCount = document.getElementById("character-count");
const messagesContainer = document.getElementById("chat-messages");
const typingIndicator = document.getElementById("typing-indicator");
const t = value => window.I18N?.t(value) || value;
let chatSessionId = null;
let isSending = false;

function useQuestion(question) {
    chatInput.value = question;
    updateCharacterCount();
    chatInput.focus();
}

document.querySelectorAll(".example-btn[data-question]").forEach(button => {
    button.addEventListener("click", () => useQuestion(t(button.dataset.question)));
});

function updateCharacterCount() {
    characterCount.textContent = `${chatInput.value.length} / 5000`;
}

function addUserMessage(message) {
    const row = document.createElement("div");
    row.className = "message-row user-row";

    const content = document.createElement("div");
    content.className = "message-content";
    const author = document.createElement("div");
    author.className = "message-author";
    author.textContent = t("Шумо");
    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    bubble.classList.add("user-bubble");
    bubble.textContent = message;
    content.append(author, bubble);

    const avatar = document.createElement("div");
    avatar.className = "message-avatar";
    avatar.textContent = "U";
    row.append(content, avatar);
    messagesContainer.appendChild(row);
    scrollToBottom();
}

function addAiMessage(message, sources = []) {
    const row = document.createElement("div");
    row.className = "message-row ai-row";
    const avatar = document.createElement("div");
    avatar.className = "message-avatar ai-avatar";
    avatar.textContent = "AI";

    const content = document.createElement("div");
    content.className = "message-content";
    const author = document.createElement("div");
    author.className = "message-author";
    author.textContent = "Ёвари AI";
    const bubble = document.createElement("div");
    bubble.className = "message-bubble ai-bubble";
    bubble.textContent = message;
    content.append(author, bubble);

    if (sources.length) {
        const sourceList = document.createElement("div");
        sourceList.className = "answer-sources";
        const heading = document.createElement("span");
        heading.className = "answer-sources-title";
        heading.textContent = t("Манбаъҳои китобӣ");
        sourceList.appendChild(heading);

        sources.forEach((source, index) => {
            const card = document.createElement("div");
            card.className = "answer-source-card";
            const title = document.createElement("span");
            title.className = "answer-source-title";
            title.textContent = `[${index + 1}] ${source.title}`;
            const meta = document.createElement("span");
            meta.className = "answer-source-meta";
            meta.textContent = [source.author, source.page_number ? `${t("Саҳифа")} ${source.page_number}` : null]
                .filter(Boolean).join(" · ");
            const excerpt = document.createElement("div");
            excerpt.className = "answer-source-excerpt";
            excerpt.textContent = source.excerpt;
            card.append(title, meta, excerpt);
            sourceList.appendChild(card);
        });
        content.appendChild(sourceList);
    }

    row.append(avatar, content);
    messagesContainer.appendChild(row);
    scrollToBottom();
}

async function sendMessage() {
    const message = chatInput.value.trim();
    if (!message || isSending) return;

    isSending = true;
    sendButton.disabled = true;
    addUserMessage(message);
    chatInput.value = "";
    updateCharacterCount();
    typingIndicator.classList.add("is-visible");
    scrollToBottom();

    try {
        const response = await fetch("/api/v1/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({ message, session_id: chatSessionId }),
        });
        const data = await response.json();
        if (response.status === 401) {
            window.location.assign("/login");
            return;
        }
        if (!response.ok) {
            throw new Error(data.detail || "Паёмро фиристодан нашуд.");
        }
        chatSessionId = data.session_id;
        addAiMessage(data.message, data.sources || []);
    } catch (error) {
        addAiMessage(`${t("Хато:")} ${error.message}`);
    } finally {
        typingIndicator.classList.remove("is-visible");
        sendButton.disabled = false;
        isSending = false;
        chatInput.focus();
    }
}

chatInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
    }
});
sendButton.addEventListener("click", sendMessage);
chatInput.addEventListener("input", () => {
    updateCharacterCount();
});

function scrollToBottom() {
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

updateCharacterCount();
scrollToBottom();
