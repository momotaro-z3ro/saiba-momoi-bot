const revealEls = document.querySelectorAll("[data-reveal]");

const revealNow = () => {
  revealEls.forEach((el, index) => {
    setTimeout(() => {
      el.classList.add("is-visible");
    }, index * 120);
  });
};

const setStatus = (message) => {
  const statusLabel = document.querySelector("#status-label");
  const statusMessage = document.querySelector("#status-message");
  if (statusLabel) statusLabel.textContent = message;
  if (statusMessage) statusMessage.textContent = message;
};

const setLoginState = (loggedIn, name) => {
  const userName = document.querySelector("#user-name");
  const guildCount = document.querySelector("#guild-count");
  if (userName) userName.textContent = loggedIn ? name : "未ログイン";
  if (guildCount) guildCount.textContent = loggedIn ? "未取得" : "未ログイン";
};

const getJson = async (url) => {
  const res = await fetch(url, { credentials: "same-origin" });
  if (!res.ok) {
    throw new Error(`Request failed: ${res.status}`);
  }
  return res.json();
};

const postJson = async (url, body) => {
  const res = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = "";
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch (err) {
      detail = await res.text();
    }
    throw new Error(detail || `Request failed: ${res.status}`);
  }
  return res.json();
};

const populateDashboard = async () => {
  const guildSelect = document.querySelector("#guild-select");
  if (!guildSelect) return;

  try {
    const me = await getJson("/api/me");
    setLoginState(true, me.user.username || me.user.id);
  } catch (err) {
    setLoginState(false, "");
    setStatus("Discord連携が必要です");
    return;
  }

  try {
    const guildData = await getJson("/api/guilds");
    const guilds = guildData.guilds || [];
    guildSelect.innerHTML = "";
    guildSelect.disabled = false;
    const botJoined = guilds.filter((guild) => guild.bot_in_guild);
    if (!botJoined.length) {
      guildSelect.innerHTML = "<option value=\"\">ギルドが見つかりません</option>";
      if (guildData.bot_error) {
        setStatus(`Bot側ギルド確認に失敗しました (${guildData.bot_error})`);
      } else {
        setStatus("Botが参加しているギルドがありません");
      }
    } else {
      guildSelect.innerHTML = "<option value=\"\">ギルドを選択</option>";
      botJoined.forEach((guild) => {
        const option = document.createElement("option");
        option.value = guild.id;
        option.textContent = `${guild.name} (${guild.id})`;
        guildSelect.appendChild(option);
      });
    }
    const guildCount = document.querySelector("#guild-count");
    if (guildCount) guildCount.textContent = `${botJoined.length} guilds`;
  } catch (err) {
    setStatus("ギルド一覧の取得に失敗しました");
  }
};

const bindForms = () => {
  const guildSelect = document.querySelector("#guild-select");
  const connectButton = document.querySelector("#connect-button");
  const loadButton = document.querySelector("#load-guilds");
  if (!guildSelect) return;

  if (connectButton) {
    connectButton.addEventListener("click", () => {
      window.location.href = "/login?next=/dashboard/discord/user";
    });
  }

  if (loadButton) {
    loadButton.addEventListener("click", () => {
      populateDashboard();
    });
  }

  const triggerForm = document.querySelector("#trigger-form");
  const replyForm = document.querySelector("#reply-form");
  const mediaForm = document.querySelector("#media-form");

  const ensureGuild = () => {
    if (!guildSelect.value) {
      setStatus("ギルドを選択してください");
      return null;
    }
    return guildSelect.value;
  };

  if (triggerForm) {
    triggerForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const guildId = ensureGuild();
      if (!guildId) return;

      const formData = new FormData(triggerForm);
      const personaKey = (formData.get("persona_key") || "").toString().trim().toLowerCase();
      const trigger = (formData.get("trigger") || "").toString().trim();
      const weight = Number(formData.get("weight") || 1);
      if (!personaKey || !trigger) {
        setStatus("ペルソナキーとトリガーを入力してください");
        return;
      }
      setStatus("送信中...");
      try {
        await postJson(`/guilds/${guildId}/personas/${personaKey}/triggers`, {
          trigger,
          weight,
        });
        setStatus("トリガーを追加しました");
        triggerForm.reset();
      } catch (err) {
        setStatus(`トリガー追加に失敗しました: ${err.message}`);
      }
    });
  }

  if (replyForm) {
    replyForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const guildId = ensureGuild();
      if (!guildId) return;

      const formData = new FormData(replyForm);
      const personaKey = (formData.get("persona_key") || "").toString().trim().toLowerCase();
      const content = (formData.get("content") || "").toString().trim();
      const weight = Number(formData.get("weight") || 1);
      if (!personaKey || !content) {
        setStatus("ペルソナキーとセリフを入力してください");
        return;
      }
      setStatus("送信中...");
      try {
        await postJson(`/guilds/${guildId}/personas/${personaKey}/replies`, {
          content,
          weight,
        });
        setStatus("セリフを追加しました");
        replyForm.reset();
      } catch (err) {
        setStatus(`セリフ追加に失敗しました: ${err.message}`);
      }
    });
  }

  if (mediaForm) {
    mediaForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const guildId = ensureGuild();
      if (!guildId) return;

      const formData = new FormData(mediaForm);
      const personaKey = (formData.get("persona_key") || "").toString().trim().toLowerCase();
      const mediaUrl = (formData.get("media_url") || "").toString().trim();
      const content = (formData.get("content") || "").toString().trim();
      const weight = Number(formData.get("weight") || 1);
      if (!personaKey || !mediaUrl) {
        setStatus("ペルソナキーとメディアURLを入力してください");
        return;
      }
      setStatus("送信中...");
      try {
        await postJson(`/guilds/${guildId}/personas/${personaKey}/replies`, {
          content: content || null,
          media_url: mediaUrl,
          weight,
        });
        setStatus("メディア返信を追加しました");
        mediaForm.reset();
      } catch (err) {
        setStatus(`メディア追加に失敗しました: ${err.message}`);
      }
    });
  }
};

const init = () => {
  revealNow();
  populateDashboard();
  bindForms();
};

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
