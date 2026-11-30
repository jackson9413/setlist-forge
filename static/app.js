/* Setlist Forge - vanilla front end. No build step, no dependencies. */
(function () {
  "use strict";

  var briefEl = document.getElementById("brief");
  var resultsEl = document.getElementById("results");
  var errorEl = document.getElementById("error");
  var samplesEl = document.getElementById("samples");
  var historyEl = document.getElementById("history");

  var lastResult = null;
  var lastSavedId = null;
  var severityFilter = "all";
  var axisFilter = "all";

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function clear(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
  }

  function showError(message) {
    errorEl.textContent = message;
    errorEl.classList.remove("hidden");
  }

  function hideError() {
    errorEl.classList.add("hidden");
    errorEl.textContent = "";
  }

  function scoreTone(score) {
    if (score >= 78) { return "good"; }
    if (score >= 58) { return "warn"; }
    return "bad";
  }

  function energyBar(value) {
    var wrap = el("span", "energy");
    if (value === null || value === undefined) { return wrap; }
    if (value <= 2) { wrap.className = "energy low"; }
    for (var i = 1; i <= 5; i += 1) {
      var bar = el("i");
      if (i <= value) { bar.className = "on"; }
      wrap.appendChild(bar);
    }
    return wrap;
  }

  function roleTag(tag) {
    var roles = ["opener", "closer", "encore", "cooldown", "filler", "medley",
                 "singalong", "needs practice", "needs work", "rusty", "new",
                 "new song", "learn", "cover"];
    return roles.indexOf(tag) >= 0;
  }

  function curveSvg(plan) {
    var ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 600 130");
    svg.setAttribute("preserveAspectRatio", "none");

    var points = plan.energy_curve || [];
    if (!points.length) { return svg; }

    var left = 24, right = 576, top = 12, bottom = 108;

    function px(index) {
      if (points.length === 1) { return (left + right) / 2; }
      return left + (right - left) * (index / (points.length - 1));
    }
    function py(value) {
      if (value === null || value === undefined) { return bottom; }
      return bottom - (bottom - top) * (value / 5);
    }

    for (var level = 1; level <= 5; level += 1) {
      var grid = document.createElementNS(ns, "line");
      grid.setAttribute("x1", String(left));
      grid.setAttribute("x2", String(right));
      grid.setAttribute("y1", String(py(level)));
      grid.setAttribute("y2", String(py(level)));
      grid.setAttribute("stroke", "#222b39");
      grid.setAttribute("stroke-width", "1");
      svg.appendChild(grid);
    }

    var idealPath = "";
    var actualPath = "";
    points.forEach(function (point, index) {
      idealPath += (index === 0 ? "M" : "L") + px(index).toFixed(1) + " " + py(point.ideal).toFixed(1) + " ";
      if (point.energy !== null && point.energy !== undefined) {
        actualPath += (index === 0 ? "M" : "L") + px(index).toFixed(1) + " " + py(point.energy).toFixed(1) + " ";
      }
    });

    var ideal = document.createElementNS(ns, "path");
    ideal.setAttribute("d", idealPath.trim());
    ideal.setAttribute("fill", "none");
    ideal.setAttribute("stroke", "#5ec8d8");
    ideal.setAttribute("stroke-width", "1.5");
    ideal.setAttribute("stroke-dasharray", "4 4");
    ideal.setAttribute("opacity", "0.65");
    svg.appendChild(ideal);

    var actual = document.createElementNS(ns, "path");
    actual.setAttribute("d", actualPath.trim());
    actual.setAttribute("fill", "none");
    actual.setAttribute("stroke", "#f2b03d");
    actual.setAttribute("stroke-width", "2.5");
    actual.setAttribute("stroke-linejoin", "round");
    svg.appendChild(actual);

    points.forEach(function (point, index) {
      if (point.energy === null || point.energy === undefined) { return; }
      var dot = document.createElementNS(ns, "circle");
      dot.setAttribute("cx", String(px(index)));
      dot.setAttribute("cy", String(py(point.energy)));
      dot.setAttribute("r", "3.5");
      dot.setAttribute("fill", "#f2b03d");
      svg.appendChild(dot);
    });

    return svg;
  }

  function renderScore(result) {
    var score = result.score;
    var head = el("div", "score-head");
    var left = el("div");
    var big = el("div", "score-big", String(score.overall));
    var tone = scoreTone(score.overall);
    big.style.color = tone === "good" ? "#55c98a" : (tone === "warn" ? "#f2b03d" : "#ef6f6f");
    left.appendChild(big);
    left.appendChild(el("div", "score-band", score.band.label));
    left.appendChild(el("div", "score-headline", result.summary.headline));
    head.appendChild(left);
    resultsEl.appendChild(head);

    var chips = el("div", "chips");
    function chip(label, value, cls) {
      var node = el("span", "chip" + (cls ? " " + cls : ""));
      node.appendChild(el("b", null, value));
      node.appendChild(document.createTextNode(" " + label));
      return node;
    }
    chips.appendChild(chip("songs", result.summary.total_songs));
    chips.appendChild(chip("on stage", result.summary.total_runtime));
    if (result.summary.target_runtime) {
      chips.appendChild(chip("slot", result.summary.target_runtime));
    }
    var counts = score.finding_counts || {};
    chips.appendChild(chip("critical", String(counts.critical || 0), counts.critical ? "bad" : "good"));
    chips.appendChild(chip("high", String(counts.high || 0), counts.high ? "warn" : "good"));
    chips.appendChild(chip("medium", String(counts.medium || 0)));
    resultsEl.appendChild(chips);

    var axes = el("div", "axes");
    score.axes.forEach(function (axis) {
      var row = el("div", "axis" + (axis.capped ? " capped" : ""));
      row.appendChild(el("div", "name", axis.label));
      var bar = el("div", "bar");
      var fill = el("div", "fill");
      fill.style.width = Math.max(2, axis.score) + "%";
      bar.appendChild(fill);
      row.appendChild(bar);
      row.appendChild(el("div", "val", String(axis.score)));
      axes.appendChild(row);
    });
    resultsEl.appendChild(axes);

    if (score.caps && score.caps.length) {
      var capBox = el("div", "trim");
      capBox.appendChild(el("b", null, "Score capped: "));
      capBox.appendChild(document.createTextNode(
        score.caps.map(function (cap) { return cap.reason; }).join("; ") + "."));
      resultsEl.appendChild(capBox);
    }
  }

  function moveFor(entry) {
    if (entry.capo) { return "capo " + entry.capo; }
    if (entry.transpose_down) { return "down " + entry.transpose_down + " st"; }
    return "";
  }

  function renderSets(result) {
    result.sets.forEach(function (plan) {
      var section = el("div", "set");
      var head = el("div", "set-head");
      head.appendChild(el("h3", null, plan.name + " - " + plan.song_count + " songs"));
      var runtime = plan.runtime;
      var line = el("div", "runtime-line");
      line.appendChild(el("b", null, runtime.total_text));
      line.appendChild(document.createTextNode(
        " on stage" + (runtime.target_text ? " of " + runtime.target_text : "") +
        " - " + runtime.fit));
      head.appendChild(line);
      section.appendChild(head);

      var curve = el("div", "curve");
      curve.appendChild(curveSvg(plan));
      section.appendChild(curve);

      var table = el("table");
      var thead = el("thead");
      var hrow = el("tr");
      ["#", "Song", "Key", "Move", "BPM", "Length", "At", "Energy", "Notes"].forEach(function (label) {
        hrow.appendChild(el("th", null, label));
      });
      thead.appendChild(hrow);
      table.appendChild(thead);

      var tbody = el("tbody");
      plan.songs.forEach(function (entry) {
        var row = el("tr");

        row.appendChild(el("td", "num", String(entry.position)));

        var song = el("td");
        song.appendChild(el("div", "song-title", entry.title));
        if (entry.artist) { song.appendChild(el("div", "song-artist", entry.artist)); }
        row.appendChild(song);

        var keyCell = el("td", "num", entry.key || "?");
        if (entry.flow && entry.flow.weight >= 8) {
          keyCell.appendChild(el("div", "flow", entry.flow.label + " (" + entry.flow.delta + " st)"));
        } else if (entry.flow && entry.flow.delta > 0) {
          keyCell.appendChild(el("div", "flow", entry.flow.label));
        }
        row.appendChild(keyCell);

        row.appendChild(el("td", "move", moveFor(entry)));
        row.appendChild(el("td", "num", entry.bpm ? String(entry.bpm) : ""));
        row.appendChild(el("td", "num", entry.length_text || ""));
        row.appendChild(el("td", "num", entry.cumulative_text || ""));

        var energyCell = el("td");
        energyCell.appendChild(energyBar(entry.energy));
        if (entry.strain && entry.strain !== "ok") {
          energyCell.appendChild(el("div", "flow", entry.strain_label + " (" + entry.ceiling_note + ")"));
        }
        row.appendChild(energyCell);

        var notes = el("td");
        (entry.tags || []).forEach(function (tag) {
          var cls = "tagpill";
          if (roleTag(tag)) { cls += " role"; }
          if (tag === "needs practice" || tag === "needs work" || tag === "rusty") { cls += " warn"; }
          notes.appendChild(el("span", cls, tag));
        });
        if (entry.notes) { notes.appendChild(el("div", "tagline", entry.notes)); }
        row.appendChild(notes);

        tbody.appendChild(row);
      });
      table.appendChild(tbody);
      section.appendChild(table);

      if (plan.gear && plan.gear.length) {
        section.appendChild(el("h3", null, "Gear"));
        var gear = el("div", "gear");
        plan.gear.forEach(function (item) {
          var chipNode = el("span", "chip");
          chipNode.appendChild(el("b", null, String(item.count)));
          chipNode.appendChild(document.createTextNode(" " + item.label));
          chipNode.title = item.songs.join(", ");
          gear.appendChild(chipNode);
        });
        section.appendChild(gear);
      }

      if (plan.trim && plan.trim.needed) {
        var trim = el("div", "trim");
        trim.appendChild(el("b", null, "Over the slot by " + plan.trim.over_text + ". "));
        trim.appendChild(document.createTextNode(
          "Drop " + plan.trim.drop.join(", ") + " to land at " + plan.trim.result_text + "."));
        section.appendChild(trim);
      }

      resultsEl.appendChild(section);
    });
  }

  function renderFindings(result) {
    resultsEl.appendChild(el("h3", null, "What to fix"));

    var toolbar = el("div", "toolbar");
    var severity = el("select");
    ["all", "critical", "high", "medium", "low", "info"].forEach(function (option) {
      var node = el("option", null, option === "all" ? "every severity" : option);
      node.value = option;
      severity.appendChild(node);
    });
    severity.value = severityFilter;
    severity.addEventListener("change", function () {
      severityFilter = severity.value;
      renderFindings(result);
    });
    toolbar.appendChild(severity);

    var axis = el("select");
    ["all", "runtime", "key", "energy", "variety", "readiness"].forEach(function (option) {
      var node = el("option", null, option === "all" ? "every axis" : option);
      node.value = option;
      axis.appendChild(node);
    });
    axis.value = axisFilter;
    axis.addEventListener("change", function () {
      axisFilter = axis.value;
      renderFindings(result);
    });
    toolbar.appendChild(axis);
    resultsEl.appendChild(toolbar);

    var list = el("div", "findings");
    var shown = 0;
    result.findings.forEach(function (finding) {
      if (severityFilter !== "all" && finding.severity !== severityFilter) { return; }
      if (axisFilter !== "all" && finding.axis !== axisFilter) { return; }
      shown += 1;
      var box = el("div", "finding " + finding.severity);
      box.appendChild(el("div", "fmeta", finding.severity + " - " + finding.axis));
      box.appendChild(el("div", "ftitle", finding.title));
      box.appendChild(el("div", "fdetail", finding.detail));
      var fix = el("div", "ffix");
      fix.appendChild(el("b", null, "Fix: "));
      fix.appendChild(document.createTextNode(finding.fix));
      box.appendChild(fix);
      if (finding.evidence && finding.evidence.length) {
        box.appendChild(el("div", "fevidence", "In: " + finding.evidence.join(", ")));
      }
      list.appendChild(box);
    });
    if (!shown) {
      list.appendChild(el("div", "hint", "Nothing matches that filter."));
    }
    resultsEl.appendChild(list);
  }

  function renderRehearsal(result) {
    var rehearsal = result.rehearsal;
    if (!rehearsal || !rehearsal.sessions || !rehearsal.sessions.length) { return; }
    resultsEl.appendChild(el("h3", null, "Rehearsal plan"));
    var wrap = el("div", "rehearsal");
    rehearsal.sessions.forEach(function (session) {
      var box = el("div", "session");
      box.appendChild(el("div", "sdate", session.date ? session.date : "Session " + session.index));
      box.appendChild(el("div", "slabel", session.label + " - about " + session.minutes + " min"));
      var list = el("ul");
      session.songs.forEach(function (song) {
        var item = el("li");
        item.appendChild(document.createTextNode(song.title));
        item.appendChild(el("span", "reason", " - " + song.reason));
        list.appendChild(item);
      });
      box.appendChild(list);
      wrap.appendChild(box);
    });
    resultsEl.appendChild(wrap);
  }

  function renderActions(result) {
    resultsEl.appendChild(el("h3", null, "Save and export"));

    var toolbar = el("div", "toolbar");
    var save = el("button", "primary small", "Save this setlist");
    save.addEventListener("click", function () {
      save.disabled = true;
      fetch("/api/sets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ brief: briefEl.value })
      }).then(function (response) { return response.json(); }).then(function (data) {
        save.disabled = false;
        if (data.error) { showError(data.error); return; }
        lastSavedId = data.id;
        loadHistory();
        renderRating(data.id);
      });
    });
    toolbar.appendChild(save);

    ["markdown", "csv", "json", "ics"].forEach(function (format) {
      var button = el("button", "small", format.toUpperCase());
      button.addEventListener("click", function () { exportAs(format); });
      toolbar.appendChild(button);
    });
    resultsEl.appendChild(toolbar);

    resultsEl.appendChild(el("div", "rating"));
  }

  function renderRating(setId) {
    var wrap = resultsEl.querySelector(".rating");
    if (!wrap) { return; }
    clear(wrap);
    wrap.appendChild(el("span", "hint", "How did the night go?"));
    for (var stars = 1; stars <= 5; stars += 1) {
      var button = el("button", null, String(stars));
      button.addEventListener("click", function () {
        fetch("/api/sets/" + setId + "/rating", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ rating: stars })
        }).then(loadHistory);
      });
      wrap.appendChild(button);
    }
  }

  function exportAs(format) {
    fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brief: briefEl.value, format: format })
    }).then(function (response) {
      if (!response.ok) { return response.json().then(function (data) { throw new Error(data.error); }); }
      return response.blob();
    }).then(function (blob) {
      var link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "setlist." + format;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    }).catch(function (error) { showError(error.message); });
  }

  function render(result) {
    clear(resultsEl);
    lastResult = result;
    renderScore(result);
    renderSets(result);
    renderFindings(result);
    renderRehearsal(result);
    renderActions(result);
  }

  function analyze() {
    hideError();
    var button = document.getElementById("analyze");
    button.disabled = true;
    button.textContent = "Building...";
    fetch("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brief: briefEl.value })
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) { throw new Error(data.error || "Could not build that setlist"); }
        return data;
      });
    }).then(function (result) {
      render(result);
    }).catch(function (error) {
      showError(error.message);
    }).then(function () {
      button.disabled = false;
      button.textContent = "Build the setlist";
    });
  }

  function loadSamples() {
    fetch("/api/samples").then(function (response) { return response.json(); }).then(function (data) {
      (data.samples || []).forEach(function (sample) {
        var button = el("button", null, sample.label);
        button.addEventListener("click", function () {
          briefEl.value = sample.brief;
          hideError();
          analyze();
        });
        samplesEl.appendChild(button);
      });
    });
  }

  function loadHistory() {
    fetch("/api/sets").then(function (response) { return response.json(); }).then(function (data) {
      clear(historyEl);
      if (!data.sets || !data.sets.length) {
        historyEl.appendChild(el("li", "hint", "Nothing saved yet."));
        return;
      }
      data.sets.forEach(function (record) {
        var item = el("li");
        var link = el("a", null, record.name);
        link.href = "#";
        link.addEventListener("click", function (event) {
          event.preventDefault();
          fetch("/api/sets/" + record.id).then(function (response) { return response.json(); })
            .then(function (full) {
              briefEl.value = full.result ? briefTextFrom(full.result) : "";
              render(full.result);
            });
        });
        item.appendChild(link);
        item.appendChild(el("span", "hscore", record.score === null ? "-" : String(record.score)));
        historyEl.appendChild(item);
      });
    });
  }

  function briefTextFrom(result) {
    var brief = result.brief || {};
    var lines = ["[Set]"];
    if (brief.name) { lines.push("Name: " + brief.name); }
    if (brief.venue) { lines.push("Venue: " + brief.venue); }
    if (brief.date) { lines.push("Date: " + brief.date); }
    if (brief.slot_minutes) { lines.push("Slot: " + brief.slot_minutes); }
    if (brief.sets) { lines.push("Sets: " + brief.sets); }
    lines.push("Talk: " + brief.talk_seconds);
    if (brief.band) { lines.push("Band: " + brief.band); }
    lines.push("");
    lines.push("[Songs]");
    (brief.songs || []).forEach(function (song) {
      var parts = [song.title];
      if (song.artist) { parts.push(song.artist); }
      if (song.key) { parts.push(song.key); }
      if (song.bpm) { parts.push(String(song.bpm)); }
      if (song.length_sec) { parts.push(String(song.length_sec)); }
      if (song.energy) { parts.push(String(song.energy)); }
      if (song.tags && song.tags.length) { parts.push(song.tags.join(", ")); }
      lines.push(parts.join(" | "));
    });
    return lines.join("\n");
  }

  document.getElementById("analyze").addEventListener("click", analyze);
  document.getElementById("clear").addEventListener("click", function () {
    briefEl.value = "";
    hideError();
    clear(resultsEl);
    var empty = el("div", "empty");
    empty.appendChild(el("h2", null, "No setlist yet"));
    empty.appendChild(el("p", null, "Load a sample or paste a brief, then press Build the setlist."));
    resultsEl.appendChild(empty);
  });
  briefEl.addEventListener("keydown", function (event) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") { analyze(); }
  });

  loadSamples();
  loadHistory();
})();
