(function () {
  const VOICE_LIBRARY_CATALOG = [
    {
      category: "🎙️ Sample Voice Commands (1–10)",
      items: [
        {
          name: "1. Monthly Marketing Report",
          desc: "Or say: “Create a PPT on digital marketing performance report”.",
          say: "Generate an Excel auto report for BeCloud",
        },
        {
          name: "2. Digital Media Plan Generation",
          desc: "Creates your monthly digital ad budget plan across channels.",
          say: "Generate media plan for January 2027",
        },
        {
          name: "3. YouTube Upload",
          desc: "Prepares title, tags, and uploads your video to YouTube.",
          say: "Preview YouTube upload metadata for my local videos",
        },
        {
          name: "4. WABlast WhatsApp Broadcasting",
          desc: "Sends WhatsApp broadcast messages to your interested buyers.",
          say: "Send WhatsApp blast to Hot leads in SkyIsTheLimit",
        },
        {
          name: "5. Offline Marketing Plan Based on Services",
          desc: "Or say: “Show me all offline marketing channels in Hyderabad” / “Shortlist 1 hoarding and 1 newspaper in Hyderabad”.",
          say: "Create a media plan for offline marketing in Hyderabad",
        },
        {
          name: "6. Payment Reconcile",
          desc: "Matches your ad spends against agency bills and flags differences.",
          say: "Reconcile last 3 months spends and invoices",
        },
        {
          name: "7. AI Meeting Notes (Offline & Online)",
          desc: "For offline say: “Aria please record offline meeting notes”. When done say: “Meeting done, send notes to participants”.",
          say: "Aria please record meeting notes",
        },
        {
          name: "8. Creative Ads Generation",
          desc: "Creates a ready-to-post ad image with text options and RERA badge.",
          say: "Generate best RERA ad creative for BeCloud",
        },
        {
          name: "9. Competitors Ads Analysis",
          desc: "Shows top-running competitor ads and what hooks are working.",
          say: "Show top long-running competitor creatives",
        },
        {
          name: "10. Previous Campaigns & Creatives",
          desc: "Analyzes past campaigns and pulls up old offer creatives.",
          say: "We ran 10:90 offer a few months back, fetch all those creatives",
        },
      ],
    },
  ];

  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function initLibrary() {
    const libraryBtn = document.getElementById("libraryBtn");
    const modal = document.getElementById("commandLibraryModal");
    const backdrop = document.getElementById("libBackdrop");
    const closeBtn = document.getElementById("libCloseBtn");
    const searchInput = document.getElementById("libSearchInput");
    const contentEl = document.getElementById("libContent");
    const assetInput = document.getElementById("assetFileInput");

    if (!modal || !contentEl) return;

    function render(filterText) {
      const q = (filterText || "").trim().toLowerCase();
      const blocks = VOICE_LIBRARY_CATALOG.map((cat) => {
        const matched = cat.items.filter(
          (it) =>
            !q ||
            cat.category.toLowerCase().includes(q) ||
            it.name.toLowerCase().includes(q) ||
            it.desc.toLowerCase().includes(q) ||
            it.say.toLowerCase().includes(q)
        );
        if (!matched.length) return "";
        return (
          '<div>' +
          '<div class="lib-cat-title">' + esc(cat.category) + '</div>' +
          '<div class="lib-grid">' +
          matched
            .map(
              (it) =>
                '<button type="button" class="lib-item" data-cmd="' + esc(it.say) + '">' +
                '<div class="lib-item-name">' + esc(it.name) + '</div>' +
                '<div class="lib-item-desc">' + esc(it.desc) + '</div>' +
                '<div class="lib-item-say">“' + esc(it.say) + '”</div>' +
                '</button>'
            )
            .join("") +
          '</div></div>'
        );
      }).filter(Boolean);

      contentEl.innerHTML = blocks.length
        ? blocks.join("")
        : '<div style="color:#94a3b8;font-size:13px;padding:12px 0;">No commands match “' + esc(filterText) + '”.</div>';

      contentEl.querySelectorAll(".lib-item[data-cmd]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const cmd = btn.getAttribute("data-cmd") || "";
          closeModal();
          if (cmd.indexOf("Click 📎") === 0) {
            if (assetInput) assetInput.click();
          } else if (cmd && typeof window.sendTextCommand === "function") {
            window.sendTextCommand(cmd);
          } else if (cmd) {
            const chatInput = document.getElementById("textChatInput");
            const chatForm = document.getElementById("textChatForm");
            if (chatInput && chatForm) {
              chatInput.value = cmd;
              chatForm.dispatchEvent(new Event("submit", { cancelable: true }));
            }
          }
        });
      });
    }

    function openModal() {
      render(searchInput ? searchInput.value : "");
      modal.classList.remove("hidden");
      modal.style.display = "flex";
      if (searchInput) setTimeout(() => searchInput.focus(), 40);
    }

    function closeModal() {
      modal.classList.add("hidden");
      modal.style.display = "none";
    }

    window.openCommandLibrary = openModal;
    window.closeCommandLibrary = closeModal;

    if (libraryBtn) libraryBtn.addEventListener("click", openModal);
    if (closeBtn) closeBtn.addEventListener("click", closeModal);
    if (backdrop) backdrop.addEventListener("click", closeModal);
    if (searchInput) {
      searchInput.addEventListener("input", () => render(searchInput.value));
    }
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !modal.classList.contains("hidden")) {
        closeModal();
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initLibrary);
  } else {
    initLibrary();
  }
})();
