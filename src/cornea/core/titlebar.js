/*
 * Cornea title bar: draws a title and the minimize, maximize and close buttons at the top of the
 * page, for a window whose native frame is hidden (Window(custom_title_bar=True)).
 *
 * Cornea adds this script and /api/titlebar.css to the pages it serves, so a page does not need
 * to. It builds its elements with the DOM (no inline script or style), so it works under the
 * default content security policy.
 */
(function () {
  "use strict";

  if (window.__corneaTitleBar) {
    return;
  }
  window.__corneaTitleBar = true;

  var PREFIX = "__API_PREFIX__";
  var SVG = "http://www.w3.org/2000/svg";
  var script = document.currentScript;
  var canMaximize = !(script && script.getAttribute("data-resizable") === "false");

  var ICONS = {
    minimize: [["M0 5.5h10"]],
    maximize: [["M0.5 0.5h9v9h-9z"]],
    restore: [["M2.5 2.5v-2h7v7h-2"], ["M0.5 2.5h7v7h-7z"]],
    close: [["M0 0l10 10M10 0L0 10"]],
  };

  function request(path, method) {
    return fetch(PREFIX + path, { method: method || "GET" }).then(function (response) {
      return response.json();
    });
  }

  function icon(name) {
    var svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 10 10");
    svg.setAttribute("aria-hidden", "true");
    ICONS[name].forEach(function (shape) {
      var path = document.createElementNS(SVG, "path");
      path.setAttribute("d", shape[0]);
      svg.appendChild(path);
    });
    return svg;
  }

  function button(action, label) {
    var element = document.createElement("button");
    element.type = "button";
    element.className = "cornea-titlebar-button";
    element.setAttribute("data-action", action);
    element.setAttribute("aria-label", label);
    element.setAttribute("title", label);
    element.appendChild(icon(action));
    return element;
  }

  function build() {
    var bar = document.createElement("div");
    bar.className = "cornea-titlebar";
    bar.setAttribute("role", "banner");

    // pywebview drags the window from elements with this class.
    var drag = document.createElement("div");
    drag.className = "cornea-titlebar-drag pywebview-drag-region";
    var title = document.createElement("span");
    title.className = "cornea-titlebar-title";
    title.textContent = document.title;
    drag.appendChild(title);

    var controls = document.createElement("div");
    controls.className = "cornea-titlebar-controls";
    var minimize = button("minimize", "Minimize");
    var maximize = canMaximize ? button("maximize", "Maximize") : null;
    var close = button("close", "Close");
    controls.appendChild(minimize);
    if (maximize) {
      controls.appendChild(maximize);
    }
    controls.appendChild(close);

    bar.appendChild(drag);
    bar.appendChild(controls);

    var maximized = false;

    function show(state) {
      if (!state) {
        return;
      }
      if (state.title) {
        title.textContent = state.title;
      }
      maximized = Boolean(state.maximized);
      if (maximize) {
        var label = maximized ? "Restore" : "Maximize";
        maximize.setAttribute("aria-label", label);
        maximize.setAttribute("title", label);
        maximize.replaceChild(icon(maximized ? "restore" : "maximize"), maximize.firstChild);
      }
    }

    function refresh() {
      return request("/window").then(show, function () {});
    }

    function toggle() {
      if (!canMaximize) {
        return;
      }
      request(maximized ? "/window/restore" : "/window/maximize", "POST").then(function () {
        // The window reports its new state a moment after it changes.
        setTimeout(refresh, 150);
      });
    }

    minimize.addEventListener("click", function () {
      request("/window/minimize", "POST").then(function () {
        setTimeout(refresh, 150);
      });
    });
    if (maximize) {
      maximize.addEventListener("click", toggle);
    }
    close.addEventListener("click", function () {
      // A page that holds the window open is told with a "cornea:close-blocked" event.
      request("/window/close", "POST");
    });
    drag.addEventListener("dblclick", toggle);

    window.addEventListener("focus", refresh);
    window.addEventListener("resize", function () {
      setTimeout(refresh, 150);
    });
    refresh();
    return bar;
  }

  function mount() {
    document.documentElement.classList.add("cornea-has-titlebar");
    document.body.insertBefore(build(), document.body.firstChild);
  }

  if (document.body) {
    mount();
  } else {
    document.addEventListener("DOMContentLoaded", mount);
  }
})();
