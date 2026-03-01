const revealEls = document.querySelectorAll("[data-reveal]");

const state = {
  guildId: null,
  personaKey: null,
  personas: [],
};

const avatarEditor = {
  image: null,
  zoom: 1,
  baseScale: 1,
  offsetX: 0,
  offsetY: 0,
  dragging: false,
  lastX: 0,
  lastY: 0,
  canvas: null,
  ctx: null,
  activeFile: null,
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

const sendJson = async (url, method, body) => {
  const res = await fetch(url, {
    method,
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

const revealNow = () => {
  revealEls.forEach((el, index) => {
    setTimeout(() => {
      el.classList.add("is-visible");
    }, index * 120);
  });
};

const updateAvatarPreview = (url) => {
  const preview = document.querySelector("#avatar-preview");
  const urlInput = document.querySelector("#avatar-url-form input[name='avatar_url']");
  if (!preview) return;
  preview.innerHTML = "";
  if (url) {
    const img = document.createElement("img");
    img.src = url;
    img.alt = "avatar";
    preview.appendChild(img);
  } else {
    const span = document.createElement("span");
    span.textContent = "NO IMAGE";
    preview.appendChild(span);
  }
  if (urlInput) {
    urlInput.value = url || "";
  }
};

const hideAvatarEditor = () => {
  const editor = document.querySelector("#avatar-editor");
  if (editor) editor.classList.add("hidden");
  avatarEditor.image = null;
  avatarEditor.activeFile = null;
};

const initAvatarEditor = () => {
  const canvas = document.querySelector("#avatar-canvas");
  if (!canvas) return;
  avatarEditor.canvas = canvas;
  avatarEditor.ctx = canvas.getContext("2d");

  const zoomInput = document.querySelector("#avatar-zoom");
  if (zoomInput) {
    zoomInput.addEventListener("input", () => {
      avatarEditor.zoom = Number(zoomInput.value || 1);
      drawAvatarCanvas();
    });
  }

  canvas.addEventListener("pointerdown", (event) => {
    avatarEditor.dragging = true;
    avatarEditor.lastX = event.clientX;
    avatarEditor.lastY = event.clientY;
    canvas.setPointerCapture(event.pointerId);
  });

  canvas.addEventListener("pointermove", (event) => {
    if (!avatarEditor.dragging) return;
    const dx = event.clientX - avatarEditor.lastX;
    const dy = event.clientY - avatarEditor.lastY;
    avatarEditor.lastX = event.clientX;
    avatarEditor.lastY = event.clientY;
    avatarEditor.offsetX += dx;
    avatarEditor.offsetY += dy;
    drawAvatarCanvas();
  });

  const stopDrag = () => {
    avatarEditor.dragging = false;
  };

  canvas.addEventListener("pointerup", stopDrag);
  canvas.addEventListener("pointerleave", stopDrag);
  canvas.addEventListener("pointercancel", stopDrag);
};

const openAvatarEditor = (file) => {
  const editor = document.querySelector("#avatar-editor");
  if (!editor || !avatarEditor.canvas) return;

  const img = new Image();
  const url = URL.createObjectURL(file);
  img.onload = () => {
    URL.revokeObjectURL(url);
    avatarEditor.image = img;
    avatarEditor.activeFile = file;
    const canvas = avatarEditor.canvas;
    const scaleX = canvas.width / img.width;
    const scaleY = canvas.height / img.height;
    avatarEditor.baseScale = Math.max(scaleX, scaleY);
    avatarEditor.zoom = 1;
    avatarEditor.offsetX = 0;
    avatarEditor.offsetY = 0;
    const zoomInput = document.querySelector("#avatar-zoom");
    if (zoomInput) zoomInput.value = "1";
    drawAvatarCanvas();
    editor.classList.remove("hidden");
  };
  img.src = url;
};

const drawAvatarCanvas = () => {
  const { canvas, ctx, image } = avatarEditor;
  if (!canvas || !ctx || !image) return;
  const scale = avatarEditor.baseScale * avatarEditor.zoom;
  const drawWidth = image.width * scale;
  const drawHeight = image.height * scale;

  let x = canvas.width / 2 - drawWidth / 2 + avatarEditor.offsetX;
  let y = canvas.height / 2 - drawHeight / 2 + avatarEditor.offsetY;

  const minX = canvas.width - drawWidth;
  const minY = canvas.height - drawHeight;
  x = Math.min(0, Math.max(minX, x));
  y = Math.min(0, Math.max(minY, y));

  avatarEditor.offsetX = x - (canvas.width / 2 - drawWidth / 2);
  avatarEditor.offsetY = y - (canvas.height / 2 - drawHeight / 2);

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, x, y, drawWidth, drawHeight);
};

const resetAvatarEditor = () => {
  avatarEditor.zoom = 1;
  avatarEditor.offsetX = 0;
  avatarEditor.offsetY = 0;
  const zoomInput = document.querySelector("#avatar-zoom");
  if (zoomInput) zoomInput.value = "1";
  drawAvatarCanvas();
};

const uploadAvatarBlob = async (blob) => {
  if (!state.guildId || !state.personaKey) {
    throw new Error("ギルドとペルソナを選択してください");
  }
  const formData = new FormData();
  formData.append("file", blob, "avatar.png");
  const res = await fetch(
    `/guilds/${state.guildId}/personas/${state.personaKey}/avatar`,
    {
      method: "POST",
      credentials: "same-origin",
      body: formData,
    }
  );
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return res.json();
};

const applyAvatarEditor = async () => {
  if (!avatarEditor.canvas || !avatarEditor.image) {
    throw new Error("画像が選択されていません");
  }
  return new Promise((resolve, reject) => {
    avatarEditor.canvas.toBlob(async (blob) => {
      if (!blob) {
        reject(new Error("画像の生成に失敗しました"));
        return;
      }
      try {
        const data = await uploadAvatarBlob(blob);
        resolve(data);
      } catch (err) {
        reject(err);
      }
    }, "image/png");
  });
};

const populateGuilds = async () => {
  const guildSelect = document.querySelector("#guild-select");
  const personaSelect = document.querySelector("#persona-select");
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
    const botJoined = guilds.filter((guild) => guild.bot_in_guild);

    guildSelect.innerHTML = "";
    if (!botJoined.length) {
      guildSelect.innerHTML = "<option value=\"\">ギルドが見つかりません</option>";
      setStatus("Botが参加しているギルドがありません");
      guildSelect.disabled = true;
      if (personaSelect) {
        personaSelect.disabled = true;
        personaSelect.innerHTML = "<option value=\"\">ギルドを選択してください</option>";
      }
      return;
    }

    guildSelect.disabled = false;
    guildSelect.innerHTML = "<option value=\"\">ギルドを選択</option>";
    botJoined.forEach((guild) => {
      const option = document.createElement("option");
      option.value = guild.id;
      option.textContent = `${guild.name} (${guild.id})`;
      guildSelect.appendChild(option);
    });

    const guildCount = document.querySelector("#guild-count");
    if (guildCount) guildCount.textContent = `${botJoined.length} guilds`;
  } catch (err) {
    setStatus("ギルド一覧の取得に失敗しました");
  }
};

const renderPersonas = () => {
  const personaList = document.querySelector("#persona-list");
  const personaSelect = document.querySelector("#persona-select");
  if (!personaList || !personaSelect) return;

  personaList.innerHTML = "";
  personaSelect.innerHTML = "";

  if (!state.personas.length) {
    personaList.innerHTML = "<div class=\"hint\">ペルソナがありません</div>";
    personaSelect.innerHTML = "<option value=\"\">ペルソナなし</option>";
    personaSelect.disabled = true;
    return;
  }

  personaSelect.disabled = false;
  personaSelect.innerHTML = "<option value=\"\">ペルソナを選択</option>";

  state.personas.forEach((persona) => {
    const option = document.createElement("option");
    option.value = persona.key;
    option.textContent = `${persona.display_name} (${persona.key})`;
    personaSelect.appendChild(option);

    const button = document.createElement("button");
    button.type = "button";
    button.className = "persona-item";
    if (persona.key === state.personaKey) {
      button.classList.add("active");
    }
    button.innerHTML = `
      <strong>${persona.display_name}</strong>
      <small>${persona.key}${persona.is_custom ? " · custom" : ""}</small>
    `;
    button.addEventListener("click", () => {
      setActivePersona(persona.key);
    });
    personaList.appendChild(button);
  });

  if (state.personaKey) {
    personaSelect.value = state.personaKey;
  }
};

const updatePersonaHeader = () => {
  const title = document.querySelector("#persona-title");
  const badge = document.querySelector("#persona-badge");
  const avatarSource = document.querySelector("#avatar-source");
  const deleteButton = document.querySelector("#persona-delete");
  const persona = state.personas.find((p) => p.key === state.personaKey);
  if (!title || !badge) return;

  if (!persona) {
    title.textContent = "ペルソナ詳細";
    badge.textContent = "未選択";
    if (avatarSource) avatarSource.textContent = "未設定";
    updateAvatarPreview(null);
    if (deleteButton) deleteButton.disabled = true;
    hideAvatarEditor();
    return;
  }

  title.textContent = `${persona.display_name} (${persona.key})`;
  badge.textContent = persona.is_custom ? "custom" : "base";
  if (avatarSource) avatarSource.textContent = persona.avatar_url ? "設定済み" : "未設定";
  updateAvatarPreview(persona.avatar_url);
  if (deleteButton) deleteButton.disabled = !persona.is_custom;
  hideAvatarEditor();
};

const setActivePersona = async (personaKey) => {
  state.personaKey = personaKey;
  renderPersonas();
  updatePersonaHeader();
  await loadPersonaDetails();
};

const loadPersonas = async () => {
  if (!state.guildId) return;
  try {
    const data = await getJson(`/guilds/${state.guildId}/personas`);
    const previousKey = state.personaKey;
    state.personas = data.personas || [];
    state.personaKey = null;
    renderPersonas();
    updatePersonaHeader();
    clearLists();
    if (previousKey && state.personas.some((p) => p.key === previousKey)) {
      await setActivePersona(previousKey);
    }
  } catch (err) {
    setStatus(`ペルソナ一覧の取得に失敗しました: ${err.message}`);
  }
};

const clearLists = () => {
  const triggerList = document.querySelector("#trigger-list");
  const replyList = document.querySelector("#reply-list");
  if (triggerList) triggerList.innerHTML = "";
  if (replyList) replyList.innerHTML = "";
};

const renderTriggerList = (triggers) => {
  const triggerList = document.querySelector("#trigger-list");
  if (!triggerList) return;
  triggerList.innerHTML = "";

  if (!triggers.length) {
    triggerList.innerHTML = "<div class=\"hint\">トリガーはありません</div>";
    return;
  }

  triggers.forEach((item) => {
    const row = document.createElement("div");
    row.className = "item-row";
    if (!item.editable) row.classList.add("readonly");

    const triggerInput = document.createElement("input");
    triggerInput.value = item.trigger || "";
    triggerInput.disabled = !item.editable;

    const weightInput = document.createElement("input");
    weightInput.type = "number";
    weightInput.min = "1";
    weightInput.max = "100";
    weightInput.value = item.weight || 1;
    weightInput.disabled = !item.editable;

    const actions = document.createElement("div");
    actions.className = "row-actions";

    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = item.source === "base" ? "base" : "guild";

    const statusBadge = document.createElement("span");
    statusBadge.className = "badge";
    statusBadge.textContent = item.enabled ? "有効" : "無効";
    if (!item.enabled) statusBadge.classList.add("inactive");

    const saveButton = document.createElement("button");
    saveButton.type = "button";
    saveButton.className = "btn ghost small";
    saveButton.textContent = "保存";
    saveButton.disabled = !item.editable;

    const enableButton = document.createElement("button");
    enableButton.type = "button";
    enableButton.className = "btn ghost small";
    enableButton.textContent = "有効";
    enableButton.disabled = !item.editable || item.enabled;

    const disableButton = document.createElement("button");
    disableButton.type = "button";
    disableButton.className = "btn ghost small";
    disableButton.textContent = "無効";
    disableButton.disabled = !item.editable || !item.enabled;

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "btn danger small";
    deleteButton.textContent = "削除";
    deleteButton.disabled = !item.editable;

    saveButton.addEventListener("click", async () => {
      if (!item.editable) return;
      setStatus("更新中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/triggers/${item.id}`,
          "PATCH",
          {
            trigger: triggerInput.value.trim(),
            weight: Number(weightInput.value || 1),
            enabled: enabledToggle.checked,
          }
        );
        setStatus("トリガーを更新しました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`更新に失敗しました: ${err.message}`);
      }
    });

    enableButton.addEventListener("click", async () => {
      if (!item.editable) return;
      setStatus("有効化中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/triggers/${item.id}`,
          "PATCH",
          { enabled: true }
        );
        setStatus("トリガーを有効にしました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`更新に失敗しました: ${err.message}`);
      }
    });

    disableButton.addEventListener("click", async () => {
      if (!item.editable) return;
      setStatus("無効化中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/triggers/${item.id}`,
          "PATCH",
          { enabled: false }
        );
        setStatus("トリガーを無効にしました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`更新に失敗しました: ${err.message}`);
      }
    });

    deleteButton.addEventListener("click", async () => {
      if (!item.editable) return;
      if (!confirm("このトリガーを削除しますか？")) return;
      setStatus("削除中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/triggers/${item.id}`,
          "DELETE",
          {}
        );
        setStatus("トリガーを削除しました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`削除に失敗しました: ${err.message}`);
      }
    });

    row.appendChild(triggerInput);
    row.appendChild(weightInput);
    actions.appendChild(badge);
    actions.appendChild(statusBadge);
    actions.appendChild(saveButton);
    actions.appendChild(enableButton);
    actions.appendChild(disableButton);
    actions.appendChild(deleteButton);
    row.appendChild(actions);
    triggerList.appendChild(row);
  });
};

const renderReplyList = (replies) => {
  const replyList = document.querySelector("#reply-list");
  if (!replyList) return;
  replyList.innerHTML = "";

  if (!replies.length) {
    replyList.innerHTML = "<div class=\"hint\">返信はありません</div>";
    return;
  }

  replies.forEach((item) => {
    const row = document.createElement("div");
    row.className = "item-row";
    if (!item.editable) row.classList.add("readonly");

    const contentInput = document.createElement("input");
    contentInput.value = item.content || "";
    contentInput.placeholder = "セリフ";
    contentInput.disabled = !item.editable;

    const mediaInput = document.createElement("input");
    mediaInput.value = item.media_url || "";
    mediaInput.placeholder = "https://...";
    mediaInput.disabled = !item.editable;

    const weightInput = document.createElement("input");
    weightInput.type = "number";
    weightInput.min = "1";
    weightInput.max = "100";
    weightInput.value = item.weight || 1;
    weightInput.disabled = !item.editable;

    const actions = document.createElement("div");
    actions.className = "row-actions";

    const badge = document.createElement("span");
    badge.className = "badge";
    badge.textContent = item.source === "base" ? "base" : "guild";

    const statusBadge = document.createElement("span");
    statusBadge.className = "badge";
    statusBadge.textContent = item.enabled ? "有効" : "無効";
    if (!item.enabled) statusBadge.classList.add("inactive");

    const saveButton = document.createElement("button");
    saveButton.type = "button";
    saveButton.className = "btn ghost small";
    saveButton.textContent = "保存";
    saveButton.disabled = !item.editable;

    const enableButton = document.createElement("button");
    enableButton.type = "button";
    enableButton.className = "btn ghost small";
    enableButton.textContent = "有効";
    enableButton.disabled = !item.editable || item.enabled;

    const disableButton = document.createElement("button");
    disableButton.type = "button";
    disableButton.className = "btn ghost small";
    disableButton.textContent = "無効";
    disableButton.disabled = !item.editable || !item.enabled;

    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.className = "btn danger small";
    deleteButton.textContent = "削除";
    deleteButton.disabled = !item.editable;

    saveButton.addEventListener("click", async () => {
      if (!item.editable) return;
      setStatus("更新中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/replies/${item.id}`,
          "PATCH",
          {
            content: contentInput.value.trim() || null,
            media_url: mediaInput.value.trim() || null,
            weight: Number(weightInput.value || 1),
            enabled: enabledToggle.checked,
          }
        );
        setStatus("返信を更新しました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`更新に失敗しました: ${err.message}`);
      }
    });

    enableButton.addEventListener("click", async () => {
      if (!item.editable) return;
      setStatus("有効化中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/replies/${item.id}`,
          "PATCH",
          { enabled: true }
        );
        setStatus("返信を有効にしました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`更新に失敗しました: ${err.message}`);
      }
    });

    disableButton.addEventListener("click", async () => {
      if (!item.editable) return;
      setStatus("無効化中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/replies/${item.id}`,
          "PATCH",
          { enabled: false }
        );
        setStatus("返信を無効にしました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`更新に失敗しました: ${err.message}`);
      }
    });

    deleteButton.addEventListener("click", async () => {
      if (!item.editable) return;
      if (!confirm("この返信を削除しますか？")) return;
      setStatus("削除中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/replies/${item.id}`,
          "DELETE",
          {}
        );
        setStatus("返信を削除しました");
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`削除に失敗しました: ${err.message}`);
      }
    });

    row.appendChild(contentInput);
    row.appendChild(mediaInput);
    row.appendChild(weightInput);
    actions.appendChild(badge);
    actions.appendChild(statusBadge);
    actions.appendChild(saveButton);
    actions.appendChild(enableButton);
    actions.appendChild(disableButton);
    actions.appendChild(deleteButton);
    row.appendChild(actions);
    replyList.appendChild(row);
  });
};

const loadPersonaDetails = async () => {
  if (!state.guildId || !state.personaKey) {
    clearLists();
    return;
  }

  try {
    const triggerData = await getJson(
      `/guilds/${state.guildId}/personas/${state.personaKey}/triggers`
    );
    renderTriggerList(triggerData.triggers || []);

    const replyData = await getJson(
      `/guilds/${state.guildId}/personas/${state.personaKey}/replies`
    );
    renderReplyList(replyData.replies || []);
  } catch (err) {
    setStatus(`詳細の取得に失敗しました: ${err.message}`);
  }
};

const bindForms = () => {
  const connectButton = document.querySelector("#connect-button");
  const loadButton = document.querySelector("#load-guilds");
  const guildSelect = document.querySelector("#guild-select");
  const personaSelect = document.querySelector("#persona-select");
  const personaForm = document.querySelector("#persona-form");
  const personaDelete = document.querySelector("#persona-delete");
  const avatarUploadForm = document.querySelector("#avatar-upload-form");
  const avatarUrlForm = document.querySelector("#avatar-url-form");
  const avatarClear = document.querySelector("#avatar-clear");
  const avatarApply = document.querySelector("#avatar-apply");
  const avatarReset = document.querySelector("#avatar-reset");
  const triggerForm = document.querySelector("#trigger-form");
  const replyForm = document.querySelector("#reply-form");

  if (connectButton) {
    connectButton.addEventListener("click", () => {
      window.location.href = "/login?next=/dashboard/discord/user";
    });
  }

  if (loadButton) {
    loadButton.addEventListener("click", () => {
      populateGuilds();
    });
  }

  if (guildSelect) {
    guildSelect.addEventListener("change", async (event) => {
      state.guildId = event.target.value || null;
      state.personaKey = null;
      hideAvatarEditor();
      if (!state.guildId) {
        clearLists();
        return;
      }
      setStatus("ペルソナを読み込み中...");
      await loadPersonas();
      setStatus("ペルソナを選択してください");
    });
  }

  if (personaSelect) {
    personaSelect.addEventListener("change", async (event) => {
      const key = event.target.value || null;
      if (!key) return;
      await setActivePersona(key);
    });
  }

  if (personaForm) {
    personaForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!state.guildId) {
        setStatus("ギルドを選択してください");
        return;
      }
      const formData = new FormData(personaForm);
      const personaKey = (formData.get("persona_key") || "").toString().trim().toLowerCase();
      const displayName = (formData.get("display_name") || "").toString().trim();
      const avatarUrl = (formData.get("avatar_url") || "").toString().trim();
      const responseRate = Number(formData.get("response_rate") || 1);
      const avatarFile = formData.get("avatar_file");

      if (!personaKey || !displayName) {
        setStatus("ペルソナキーと表示名を入力してください");
        return;
      }

      setStatus("作成中...");
      try {
        await sendJson(`/guilds/${state.guildId}/personas`, "POST", {
          persona_key: personaKey,
          display_name: displayName,
          avatar_url: avatarUrl || null,
          response_rate: responseRate,
        });
        setStatus("ペルソナを作成しました");
        personaForm.reset();
        await loadPersonas();
        await setActivePersona(personaKey);
        if (avatarFile && avatarFile.size) {
          openAvatarEditor(avatarFile);
        }
      } catch (err) {
        setStatus(`作成に失敗しました: ${err.message}`);
      }
    });
  }

  const ensurePersona = () => {
    if (!state.guildId) {
      setStatus("ギルドを選択してください");
      return false;
    }
    if (!state.personaKey) {
      setStatus("ペルソナを選択してください");
      return false;
    }
    return true;
  };

  if (personaDelete) {
    personaDelete.addEventListener("click", async () => {
      if (!ensurePersona()) return;
      const persona = state.personas.find((p) => p.key === state.personaKey);
      if (!persona || !persona.is_custom) {
        setStatus("ベースペルソナは削除できません");
        return;
      }
      if (!confirm(`${persona.display_name} を削除しますか？`)) return;
      setStatus("削除中...");
      try {
        await sendJson(`/guilds/${state.guildId}/personas/${state.personaKey}`, "DELETE", {});
        setStatus("ペルソナを削除しました");
        state.personaKey = null;
        await loadPersonas();
      } catch (err) {
        setStatus(`削除に失敗しました: ${err.message}`);
      }
    });
  }

  if (avatarUploadForm) {
    const fileInput = avatarUploadForm.querySelector("input[name='avatar_file']");
    if (fileInput) {
      fileInput.addEventListener("change", () => {
        const file = fileInput.files && fileInput.files[0];
        if (file) {
          openAvatarEditor(file);
        }
      });
    }

    avatarUploadForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!ensurePersona()) return;
      if (!avatarEditor.image) {
        setStatus("画像ファイルを選択してください");
        return;
      }
      setStatus("アップロード中...");
      try {
        const data = await applyAvatarEditor();
        updateAvatarPreview(data.avatar_url);
        setStatus("アバターを更新しました");
        hideAvatarEditor();
        await loadPersonas();
      } catch (err) {
        setStatus(`アップロードに失敗しました: ${err.message}`);
      }
    });
  }

  if (avatarApply) {
    avatarApply.addEventListener("click", async () => {
      if (!ensurePersona()) return;
      if (!avatarEditor.image) {
        setStatus("画像ファイルを選択してください");
        return;
      }
      setStatus("アップロード中...");
      try {
        const data = await applyAvatarEditor();
        updateAvatarPreview(data.avatar_url);
        setStatus("アバターを更新しました");
        hideAvatarEditor();
        await loadPersonas();
      } catch (err) {
        setStatus(`アップロードに失敗しました: ${err.message}`);
      }
    });
  }

  if (avatarReset) {
    avatarReset.addEventListener("click", () => {
      resetAvatarEditor();
    });
  }

  if (avatarUrlForm) {
    avatarUrlForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!ensurePersona()) return;
      const urlInput = avatarUrlForm.querySelector("input[name='avatar_url']");
      const avatarUrl = urlInput ? urlInput.value.trim() : "";
      if (!avatarUrl) {
        setStatus("URLを入力してください");
        return;
      }
      setStatus("保存中...");
      try {
        await sendJson(`/guilds/${state.guildId}/personas/${state.personaKey}`, "PATCH", {
          avatar_url: avatarUrl,
        });
        setStatus("URLを保存しました");
        await loadPersonas();
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`保存に失敗しました: ${err.message}`);
      }
    });
  }

  if (avatarClear) {
    avatarClear.addEventListener("click", async () => {
      if (!ensurePersona()) return;
      setStatus("クリア中...");
      try {
        await sendJson(`/guilds/${state.guildId}/personas/${state.personaKey}`, "PATCH", {
          clear_avatar: true,
        });
        setStatus("アバターをクリアしました");
        updateAvatarPreview(null);
        await loadPersonas();
      } catch (err) {
        setStatus(`クリアに失敗しました: ${err.message}`);
      }
    });
  }

  if (triggerForm) {
    triggerForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!ensurePersona()) return;

      const formData = new FormData(triggerForm);
      const trigger = (formData.get("trigger") || "").toString().trim();
      const weight = Number(formData.get("weight") || 1);
      if (!trigger) {
        setStatus("トリガー語を入力してください");
        return;
      }
      setStatus("追加中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/triggers`,
          "POST",
          { trigger, weight }
        );
        setStatus("トリガーを追加しました");
        triggerForm.reset();
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`トリガー追加に失敗しました: ${err.message}`);
      }
    });
  }

  if (replyForm) {
    replyForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!ensurePersona()) return;

      const formData = new FormData(replyForm);
      const content = (formData.get("content") || "").toString().trim();
      const mediaUrl = (formData.get("media_url") || "").toString().trim();
      const weight = Number(formData.get("weight") || 1);
      if (!content && !mediaUrl) {
        setStatus("セリフかメディアURLを入力してください");
        return;
      }
      setStatus("追加中...");
      try {
        await sendJson(
          `/guilds/${state.guildId}/personas/${state.personaKey}/replies`,
          "POST",
          {
            content: content || null,
            media_url: mediaUrl || null,
            weight,
          }
        );
        setStatus("返信を追加しました");
        replyForm.reset();
        await loadPersonaDetails();
      } catch (err) {
        setStatus(`返信追加に失敗しました: ${err.message}`);
      }
    });
  }
};

const init = () => {
  revealNow();
  initAvatarEditor();
  populateGuilds();
  bindForms();
};

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
