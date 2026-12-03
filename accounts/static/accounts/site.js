// LeBonEtranger: behaviour shared by every page.
// Everything here is progressive: the site works without JavaScript.
(function () {
    "use strict";

    const stringsTag = document.getElementById("ui-strings");
    const T = stringsTag ? JSON.parse(stringsTag.textContent) : {};
    const lang = document.documentElement.lang || "fr";

    function ready(fn) {
        if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", fn);
        else fn();
    }

    function on(selector, event, handler) {
        document.addEventListener(event, function (e) {
            const target = e.target.closest(selector);
            if (target) handler(e, target);
        });
    }

    // ------------------------------------------------------------- menus
    // <details class="menu">: close on outside click, on Escape, and when another opens.
    document.addEventListener("click", function (e) {
        document.querySelectorAll("details.menu[open]").forEach(function (menu) {
            if (!menu.contains(e.target)) menu.removeAttribute("open");
        });
    });
    document.addEventListener("keydown", function (e) {
        if (e.key !== "Escape") return;
        document.querySelectorAll("details.menu[open]").forEach(function (menu) {
            menu.removeAttribute("open");
            const summary = menu.querySelector("summary");
            if (summary) summary.focus();
        });
    });

    // ------------------------------------------------------------- flash messages
    function dismiss(flash) {
        flash.classList.add("is-leaving");
        setTimeout(function () { flash.remove(); }, 260);
    }
    on(".flash-close", "click", function (e, button) { dismiss(button.closest(".flash")); });

    // ------------------------------------------------------------- confirmations
    on("form[data-confirm]", "submit", function (e, form) {
        if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    });

    // ------------------------------------------------------------- quick picks
    on("[data-fill]", "click", function (e, chip) {
        const input = document.querySelector(chip.dataset.fill);
        if (!input) return;
        input.value = chip.dataset.value;
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.focus();
    });

    // ------------------------------------------------------------- swap departure / arrival
    on("[data-swap]", "click", function (e, button) {
        const ids = button.dataset.swap.split(",");
        const a = document.getElementById(ids[0]);
        const b = document.getElementById(ids[1]);
        if (!a || !b) return;
        const value = a.value;
        a.value = b.value;
        b.value = value;
        [a, b].forEach(function (input) { input.dispatchEvent(new Event("input", { bubbles: true })); });
        button.classList.toggle("is-swapped");
    });

    // ------------------------------------------------------------- show / hide password
    on("[data-password-toggle]", "click", function (e, button) {
        const input = button.parentElement.querySelector("input");
        const show = input.type === "password";
        input.type = show ? "text" : "password";
        button.setAttribute("aria-pressed", show ? "true" : "false");
        button.setAttribute("aria-label", show ? T.hidePassword : T.showPassword);
    });

    // ------------------------------------------------------------- client-side checks
    function fieldMessage(input) {
        if (input.disabled || input.closest("[hidden]")) return "";
        const value = input.value.trim();
        if (input.required && !value) return T.required;
        if (value && input.type === "email" && !input.validity.valid) return T.email;
        if (value && input.type === "number" && !input.validity.valid) return T.number;
        return "";
    }

    function clearError(input) {
        input.removeAttribute("aria-invalid");
        const field = input.closest(".field");
        const error = field && field.querySelector(".field-error.is-client");
        if (error) error.remove();
    }

    on("form[data-validate]", "submit", function (e, form) {
        let first = null;
        form.querySelectorAll("input, textarea, select").forEach(function (input) {
            if (input.type === "hidden") return;
            clearError(input);
            const message = fieldMessage(input);
            if (!message) return;
            input.setAttribute("aria-invalid", "true");
            const error = document.createElement("small");
            error.className = "field-error is-client";
            error.textContent = message;
            (input.closest(".field") || input.parentElement).appendChild(error);
            if (!first) first = input;
        });
        if (first) {
            e.preventDefault();
            e.stopImmediatePropagation();
            // flatpickr hides the real input: focus the visible one.
            const visible = first._flatpickr && first._flatpickr.altInput ? first._flatpickr.altInput : first;
            visible.focus();
        }
    });
    document.addEventListener("input", function (e) {
        if (e.target.matches && e.target.matches("[aria-invalid]")) clearError(e.target);
    });

    // Never submit twice on a slow connection.
    document.addEventListener("submit", function (e) {
        if (e.defaultPrevented) return;
        const button = e.target.querySelector("button[type=submit].btn");
        if (button) setTimeout(function () { button.classList.add("is-busy"); }, 0);
    });

    // ------------------------------------------------------------- character counters
    function updateCounter(textarea) {
        const counter = textarea.parentElement.querySelector(".field-counter");
        if (counter) counter.textContent = textarea.value.length + " / " + textarea.maxLength;
    }
    document.addEventListener("input", function (e) {
        if (e.target.matches && e.target.matches("textarea[maxlength]")) updateCounter(e.target);
    });

    // ------------------------------------------------------------- show a block when a box is ticked
    function syncToggle(checkbox) {
        const target = document.getElementById(checkbox.dataset.reveals);
        if (!target) return;
        target.hidden = !checkbox.checked;
        target.querySelectorAll("input").forEach(function (input) {
            input.required = checkbox.checked;
            if (!checkbox.checked) input.value = "";
        });
        // Fields elsewhere that go with it (connecting flights next to each layover).
        document.querySelectorAll('[data-follows="' + checkbox.dataset.reveals + '"]').forEach(function (el) {
            el.hidden = !checkbox.checked;
            if (!checkbox.checked) el.querySelectorAll("input").forEach(function (input) { input.value = ""; });
        });
    }
    document.addEventListener("change", function (e) {
        if (e.target.matches && e.target.matches("[data-reveals]")) syncToggle(e.target);
    });

    // ------------------------------------------------------------- show / hide a block (prices)
    // A checkbox with data-shows="id" shows the block while ticked; a radio
    // with data-shows or data-hides shows or hides it when chosen.
    function syncShows(input) {
        const id = input.dataset.shows || input.dataset.hides;
        const target = document.getElementById(id);
        if (!target) return;
        if (input.type === "checkbox") target.hidden = !input.checked;
        else if (input.checked) target.hidden = !!input.dataset.hides;
    }
    document.addEventListener("change", function (e) {
        if (e.target.matches && e.target.matches("[data-shows], [data-hides]")) syncShows(e.target);
    });

    // ------------------------------------------------------------- phone: "Other" calling code
    document.addEventListener("change", function (e) {
        if (!(e.target.matches && e.target.matches("[data-dial]"))) return;
        const other = e.target.parentElement.querySelector(".dial-other");
        if (!other) return;
        other.hidden = e.target.value !== "OTHER";
        if (!other.hidden) other.focus();
    });

    // ------------------------------------------------------------- chat: attach a photo or a PDF
    function composerOf(el) { return el.closest("[data-composer]"); }
    function showAttachment(form) {
        const input = form.querySelector("[data-attach-input]");
        const preview = form.querySelector("[data-attach-preview]");
        const error = form.querySelector("[data-attach-error]");
        const file = input.files && input.files[0];
        error.hidden = true;
        if (file && file.size > Number(input.dataset.maxBytes || 0)) {
            input.value = "";
            error.hidden = false;
            preview.hidden = true;
            return;
        }
        preview.hidden = !file;
        if (file) {
            const kb = file.size / 1024;
            const size = kb >= 1024 ? (kb / 1024).toFixed(1) + " " + (T.mb || "Mo") : Math.max(1, Math.round(kb)) + " " + (T.kb || "Ko");
            form.querySelector("[data-attach-name]").textContent = file.name + " · " + size;
        }
    }
    document.addEventListener("change", function (e) {
        if (e.target.matches && e.target.matches("[data-attach-input]")) showAttachment(composerOf(e.target));
    });
    on("[data-attach-clear]", "click", function (e, button) {
        const form = composerOf(button);
        form.querySelector("[data-attach-input]").value = "";
        showAttachment(form);
    });
    // Text or a file is enough; neither: do nothing.
    document.addEventListener("submit", function (e) {
        const form = e.target;
        if (!form.matches || !form.matches("[data-composer]")) return;
        const text = form.querySelector("textarea").value.trim();
        const input = form.querySelector("[data-attach-input]");
        if (!text && !(input.files && input.files.length)) e.preventDefault();
    }, true);

    // ------------------------------------------------------------- services form: show what the type needs
    function camel(key) { return key.replace(/-([a-z])/g, function (_m, c) { return c.toUpperCase(); }); }
    // First match among: kind-category, category-kind, kind, category, default.
    function pick(el, prefix, kind, cat) {
        const keys = [kind + "-" + cat, cat + "-" + kind, kind, cat, "default"];
        for (let i = 0; i < keys.length; i++) {
            const value = el.dataset[camel(prefix + "-" + keys[i])];
            if (value !== undefined) return value;
        }
        return null;
    }
    function syncService(form) {
        const kindInput = form.querySelector('input[name="kind"]:checked');
        const catInput = form.querySelector('input[name="category"]:checked');
        const kind = kindInput ? kindInput.value : "request";
        const cat = catInput ? catInput.value : "";
        const paidInput = form.querySelector('input[name="paid"]:checked');
        const paid = !!(paidInput && paidInput.value);

        form.querySelectorAll("[data-categories], [data-kinds]").forEach(function (el) {
            const cats = el.dataset.categories ? el.dataset.categories.split(" ") : null;
            const kinds = el.dataset.kinds ? el.dataset.kinds.split(" ") : null;
            el.hidden = (cats && cats.indexOf(cat) === -1) || (kinds && kinds.indexOf(kind) === -1);
        });
        // A type that can't be offered was ticked, then "Je propose" chosen: untick it.
        if (catInput && catInput.closest("[hidden]")) {
            catInput.checked = false;
            syncService(form);
            return;
        }
        form.querySelectorAll("[data-t-default], [data-t-offer], [data-t-request], [data-t-sell], [data-t-seek]").forEach(function (el) {
            const text = pick(el, "t", kind, cat);
            if (text === null) return;
            const extra = el.querySelector(".optional");
            el.textContent = text;
            if (extra) el.appendChild(extra);
        });
        form.querySelectorAll("[data-ph-default], [data-ph-shopping], [data-ph-shopping-offer]").forEach(function (el) {
            const text = pick(el, "ph", kind, cat);
            if (text) el.placeholder = text;
        });
        const details = form.querySelector("[data-paid-details]");
        if (details) details.hidden = !paid;

        // French cities suggested where the journey stays in France (carpooling, documents).
        form.querySelectorAll("[data-cities-for]").forEach(function (input) {
            if (input.dataset.citiesFor.split(" ").indexOf(cat) !== -1) input.setAttribute("list", "fr-cities");
            else input.removeAttribute("list");
        });
        // Shopping, documents and carpooling take cities, not airports: no airport list there.
        form.querySelectorAll("[data-plain-for]").forEach(function (input) {
            const plain = input.dataset.plainFor.split(" ").indexOf(cat) !== -1;
            input.dataset.manual = plain ? "true" : "";
            const picker = input.closest(".airport-picker");
            if (picker) {
                picker.classList.toggle("is-manual", plain);
                if (plain) {
                    picker.classList.remove("is-open");
                    const list = picker.querySelector(".airport-picker-list");
                    if (list) list.hidden = true;
                }
            }
        });
    }
    document.addEventListener("change", function (e) {
        const form = e.target.closest && e.target.closest("[data-service-form]");
        if (form) syncService(form);
    });

    // ------------------------------------------------------------- airport not in the list (layovers)
    function setManual(button, on) {
        const input = document.getElementById(button.dataset.manualAirport);
        if (!input) return;
        if (!input.dataset.listPlaceholder) input.dataset.listPlaceholder = input.placeholder;
        input.dataset.manual = on ? "true" : "";
        input.placeholder = on ? button.dataset.onPlaceholder : input.dataset.listPlaceholder;
        const picker = input.closest(".airport-picker");
        if (picker) {
            picker.classList.toggle("is-manual", on);
            picker.classList.remove("is-open");
            const list = picker.querySelector(".airport-picker-list");
            if (list) list.hidden = true;
        }
        button.textContent = on ? button.dataset.onText : button.dataset.offText;
        button.setAttribute("aria-pressed", on ? "true" : "false");
    }
    on("[data-manual-airport]", "click", function (e, button) {
        const turnOn = button.getAttribute("aria-pressed") !== "true";
        setManual(button, turnOn);
        const input = document.getElementById(button.dataset.manualAirport);
        if (input) {
            if (turnOn) input.value = "";
            input.focus();
        }
    });

    // ------------------------------------------------------------- optional layovers (max 2)
    function syncStops(box) {
        const stops = Array.from(box.querySelectorAll("[data-stop]"));
        const open = stops.filter(function (stop) { return !stop.hidden; });
        const add = box.querySelector("[data-add-stop]");
        if (add) add.hidden = open.length >= stops.length;
        const form = box.closest("form");
        if (form) {
            form.querySelectorAll("[data-when-stops]").forEach(function (el) { el.hidden = open.length === 0; });
        }
    }
    on("[data-add-stop]", "click", function (e, button) {
        const box = button.closest("[data-stopovers]");
        const next = box.querySelector("[data-stop][hidden]");
        if (!next) return;
        next.hidden = false;
        const input = next.querySelector("input");
        if (input) input.focus();
        syncStops(box);
    });
    on("[data-remove-stop]", "click", function (e, button) {
        const box = button.closest("[data-stopovers]");
        const stops = Array.from(box.querySelectorAll("[data-stop]"));
        const index = stops.indexOf(button.closest("[data-stop]"));
        // Shift the later layovers (airport and connecting flight) up, then hide the last open one.
        const inputsOf = function (stop) { return Array.from(stop.querySelectorAll("input")); };
        for (let i = index; i < stops.length - 1; i++) {
            const from = inputsOf(stops[i + 1]);
            inputsOf(stops[i]).forEach(function (input, k) { input.value = from[k] ? from[k].value : ""; });
        }
        const open = stops.filter(function (stop) { return !stop.hidden; });
        const last = open[open.length - 1];
        inputsOf(last).forEach(function (input) { input.value = ""; });
        last.hidden = true;
        stops.forEach(function (stop) {
            inputsOf(stop).forEach(function (input) {
                input.removeAttribute("aria-invalid");
                input.dispatchEvent(new Event("input", { bubbles: true }));
            });
        });
        syncStops(box);
    });

    // ------------------------------------------------------------- luggage tag preview
    function updateTag(tag) {
        const form = document.getElementById(tag.dataset.tagFor);
        if (!form) return;
        let filled = 0;
        let total = 0;
        tag.querySelectorAll("[data-tag-field]").forEach(function (out) {
            const input = form.querySelector("[name='" + out.dataset.tagField + "']");
            if (!input) return;
            total += 1;
            let value = input.value.trim();
            if (input._flatpickr && input._flatpickr.altInput) value = input._flatpickr.altInput.value;
            if (value) {
                filled += 1;
                out.textContent = value + (out.dataset.suffix || "");
                out.classList.remove("placeholder");
            } else {
                out.textContent = out.dataset.empty || "—";
                out.classList.add("placeholder");
            }
        });
        tag.classList.toggle("is-ready", total > 0 && filled === total);
    }
    function refreshTags() { document.querySelectorAll("[data-tag-for]").forEach(updateTag); }
    document.addEventListener("input", refreshTags);
    document.addEventListener("change", refreshTags);

    // ------------------------------------------------------------- chat
    function setupChat() {
        const stream = document.querySelector(".chat-stream");
        if (stream) {
            const marker = stream.querySelector("#new-messages");
            if (marker) marker.scrollIntoView({ block: "center" });
            else stream.scrollTop = stream.scrollHeight;
        }
        const box = document.querySelector(".composer textarea");
        if (!box) return;
        const grow = function () {
            box.style.height = "auto";
            box.style.height = Math.min(box.scrollHeight, 160) + "px";
        };
        box.addEventListener("input", grow);
        // Enter sends on a computer; Shift+Enter makes a new line. Phones keep Enter for new lines.
        box.addEventListener("keydown", function (e) {
            if (e.key === "Enter" && !e.shiftKey && !e.isComposing && window.matchMedia("(pointer: fine)").matches) {
                e.preventDefault();
                if (box.value.trim()) box.form.requestSubmit();
            }
        });
    }

    // ------------------------------------------------------------- date and time pickers
    function setupPickers() {
        if (typeof flatpickr === "undefined") return;
        const locale = lang === "fr" && flatpickr.l10ns && flatpickr.l10ns.fr ? "fr" : "default";

        document.querySelectorAll("input[data-date]").forEach(function (input) {
            const picker = flatpickr(input, {
                locale: locale,
                dateFormat: "Y-m-d",
                altInput: true,
                altFormat: lang === "fr" ? "d/m/Y" : "M j, Y",
                altInputClass: "input flatpickr-input form-control",
                minDate: input.dataset.date === "future" ? "today" : null,
                disableMobile: true,
                monthSelectorType: "static",
                onChange: refreshTags
            });
            if (picker.altInput) {
                picker.altInput.id = input.id + "-display";
                picker.altInput.placeholder = input.placeholder;
                const label = document.querySelector("label[for='" + input.id + "']");
                if (label) label.setAttribute("for", picker.altInput.id);
            }
        });

        document.querySelectorAll("input[data-time]").forEach(function (input) {
            flatpickr(input, {
                enableTime: true,
                noCalendar: true,
                dateFormat: "H:i",
                time_24hr: true,
                minuteIncrement: 5,
                disableMobile: true,
                onChange: refreshTags
            });
        });
    }

    ready(function () {
        setupPickers();
        setupChat();
        document.querySelectorAll("textarea[maxlength]").forEach(updateCounter);
        document.querySelectorAll("[data-reveals]").forEach(syncToggle);
        document.querySelectorAll("[data-stopovers]").forEach(syncStops);
        document.querySelectorAll("[data-shows], [data-hides]").forEach(syncShows);
        document.querySelectorAll("[data-service-form]").forEach(syncService);
        setTimeout(function () { document.querySelectorAll("[data-service-form]").forEach(syncService); }, 0);
        refreshTags();

        // Success messages leave on their own; errors stay until closed.
        document.querySelectorAll(".flash-success, .flash-info").forEach(function (flash) {
            setTimeout(function () { if (flash.isConnected) dismiss(flash); }, 7000);
        });
    });
})();
