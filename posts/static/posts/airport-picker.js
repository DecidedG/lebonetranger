// Airport picker: turns every <input data-airport-picker> into a text box
// with a filterable dropdown of airports. Free text is still accepted, the
// list only suggests. Airport data comes from {% airport_picker_assets %}.
(function () {
    "use strict";

    const dataTag = document.getElementById("airport-data");
    if (!dataTag) return;

    const stringsTag = document.getElementById("ui-strings");
    const T = stringsTag ? JSON.parse(stringsTag.textContent) : {};

    // Lower-case and strip accents so "orleans" finds "Orléans".
    function normalise(text) {
        return (text || "")
            .normalize("NFD")
            .replace(/[̀-ͯ]/g, "")
            .toLowerCase()
            .trim();
    }

    const airports = JSON.parse(dataTag.textContent).map(function (a) {
        return Object.assign({}, a, {
            haystack: normalise(
                [a.label, a.code, a.city, a.country].concat(a.aliases).join(" ")
            ),
        });
    });

    function matches(query) {
        const words = normalise(query).split(/\s+/).filter(Boolean);
        if (!words.length) return airports;

        const exactCode = query.trim().length === 3
            ? normalise(query)
            : null;

        return airports
            .filter(function (a) {
                return words.every(function (w) { return a.haystack.includes(w); });
            })
            .sort(function (a, b) {
                // An exact IATA code goes first, then city-name hits.
                const rank = function (x) {
                    if (exactCode && normalise(x.code) === exactCode) return 0;
                    if (normalise(x.city).startsWith(words[0])) return 1;
                    return 2;
                };
                return rank(a) - rank(b);
            });
    }

    let counter = 0;

    function enhance(input) {
        const listId = "airport-list-" + (++counter);

        const wrapper = document.createElement("div");
        wrapper.className = "airport-picker";
        input.parentNode.insertBefore(wrapper, input);
        wrapper.appendChild(input);

        const toggle = document.createElement("button");
        toggle.type = "button";
        toggle.className = "airport-picker-toggle";
        toggle.tabIndex = -1;
        toggle.setAttribute("aria-label", T.airportList || "Aéroports");
        wrapper.appendChild(toggle);

        const list = document.createElement("ul");
        list.className = "airport-picker-list";
        list.id = listId;
        list.setAttribute("role", "listbox");
        list.hidden = true;
        wrapper.appendChild(list);

        input.setAttribute("role", "combobox");
        input.setAttribute("aria-autocomplete", "list");
        input.setAttribute("aria-controls", listId);
        input.setAttribute("aria-expanded", "false");
        input.setAttribute("autocomplete", "off");

        let results = [];
        let active = -1;

        function setActive(index) {
            const items = list.children;
            if (active >= 0 && items[active]) {
                items[active].classList.remove("is-active");
                items[active].setAttribute("aria-selected", "false");
            }
            active = index;
            if (active >= 0 && items[active]) {
                items[active].classList.add("is-active");
                items[active].setAttribute("aria-selected", "true");
                items[active].scrollIntoView({ block: "nearest" });
                input.setAttribute("aria-activedescendant", items[active].id);
            } else {
                input.removeAttribute("aria-activedescendant");
            }
        }

        function render(query) {
            results = matches(query);
            list.innerHTML = "";
            active = -1;

            if (!results.length) {
                const empty = document.createElement("li");
                empty.className = "airport-picker-empty";
                empty.textContent = T.noAirport || "Aucun aéroport trouvé.";
                list.appendChild(empty);
                return;
            }

            results.forEach(function (a, i) {
                const item = document.createElement("li");
                item.id = listId + "-" + i;
                item.className = "airport-picker-option";
                item.setAttribute("role", "option");
                item.setAttribute("aria-selected", "false");

                const code = document.createElement("span");
                code.className = "airport-picker-code";
                code.textContent = a.code;

                const text = document.createElement("span");
                text.className = "airport-picker-text";

                const name = document.createElement("span");
                name.className = "airport-picker-name";
                name.textContent = a.label.replace(" (" + a.code + ")", "");

                const country = document.createElement("span");
                country.className = "airport-picker-country";
                country.textContent = a.country;

                text.appendChild(name);
                text.appendChild(country);
                item.appendChild(code);
                item.appendChild(text);

                // mousedown so the choice lands before the input blurs
                item.addEventListener("mousedown", function (event) {
                    event.preventDefault();
                    choose(i);
                });

                list.appendChild(item);
            });
        }

        function open(query) {
            // "Not in the list": the field is plain text, no suggestions.
            if (input.dataset.manual === "true") return;
            render(query);
            list.hidden = false;
            wrapper.classList.add("is-open");
            input.setAttribute("aria-expanded", "true");
        }

        function close() {
            list.hidden = true;
            wrapper.classList.remove("is-open");
            input.setAttribute("aria-expanded", "false");
            setActive(-1);
        }

        function choose(index) {
            const airport = results[index];
            if (!airport) return;
            input.value = airport.label;
            input.dispatchEvent(new Event("change", { bubbles: true }));
            close();
        }

        input.addEventListener("focus", function () { open(""); });
        input.addEventListener("click", function () {
            if (list.hidden) open("");
        });
        input.addEventListener("input", function () { open(input.value); });
        input.addEventListener("blur", close);

        input.addEventListener("keydown", function (event) {
            if (event.key === "ArrowDown") {
                event.preventDefault();
                if (list.hidden) open(input.value);
                setActive(Math.min(active + 1, results.length - 1));
            } else if (event.key === "ArrowUp") {
                event.preventDefault();
                setActive(Math.max(active - 1, 0));
            } else if (event.key === "Enter") {
                if (!list.hidden && active >= 0) {
                    event.preventDefault();
                    choose(active);
                }
            } else if (event.key === "Escape") {
                close();
            }
        });

        toggle.addEventListener("mousedown", function (event) {
            event.preventDefault();
            if (list.hidden) {
                input.focus();
                open("");
            } else {
                close();
            }
        });
    }

    function init() {
        document.querySelectorAll("input[data-airport-picker]").forEach(enhance);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
