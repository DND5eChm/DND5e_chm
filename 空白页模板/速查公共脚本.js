/* 速查公共检索引擎 - ES5 兼容 (CHM MSHTML & 现代浏览器) */
(function (win, doc) {
	var CR_VALUES = [
		"0", "1/8", "1/4", "1/2", "1", "2", "3", "4", "5", "6", "7", "8", "9",
		"10", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21",
		"22", "23", "24", "25", "26", "27", "28", "29", "30"
	];
	var CR_MAP = {};
	for (var c = 0; c < CR_VALUES.length; c++) {
		CR_MAP[CR_VALUES[c]] = c;
	}

	function trimStr(s) {
		return (s || "").replace(/^\s+|\s+$/g, "");
	}

	win.toggleVisibility = function () {
		var div = doc.getElementById("filterDiv");
		var btn = doc.getElementById("toggleBtn");
		if (!div || !btn) return;
		var isHidden = (div.style.display === "none") ||
			(div.currentStyle && div.currentStyle.display === "none") ||
			(div.offsetHeight === 0);
		if (isHidden) {
			div.style.display = "block";
			btn.innerText = "隐藏筛选";
		} else {
			div.style.display = "none";
			btn.innerText = "显示筛选";
		}
	};

	var currentFontPx = 18;
	function applyFontSize(px) {
		if (px < 14) px = 14;
		if (px > 30) px = 30;
		currentFontPx = px;
		if (doc.body) doc.body.style.fontSize = px + "px";
		try {
			if (win.localStorage) win.localStorage.setItem("sucha_font_px", String(px));
		} catch (e) {}
	}
	win.changeFontSize = function (delta) {
		applyFontSize(currentFontPx + delta);
	};
	try {
		if (win.localStorage) {
			var savedPx = parseInt(win.localStorage.getItem("sucha_font_px"), 10);
			if (savedPx >= 14 && savedPx <= 30) currentFontPx = savedPx;
		}
	} catch (e) {}

	win.createTableSearcher = function (cfg) {
		applyFontSize(currentFontPx);
		var table = doc.getElementById(cfg.tableId) || doc.getElementsByTagName("table")[0];
		if (!table) return;
		var rows = table.getElementsByTagName("tr");
		var items = [];
		var i, j, row, tagsAttr, tagArr, tagMap, crIdx;

		for (i = 1; i < rows.length; i++) {
			row = rows[i];
			tagsAttr = row.getAttribute("tags");
			if (tagsAttr === null) continue;

			tagArr = trimStr(tagsAttr).split(/[\s\/、]+/);
			tagMap = {};
			crIdx = -1;
			for (j = 0; j < tagArr.length; j++) {
				if (!tagArr[j]) continue;
				tagMap[tagArr[j]] = true;
				if (cfg.hasCR && CR_MAP.hasOwnProperty(tagArr[j])) {
					crIdx = CR_MAP[tagArr[j]];
				}
			}

			items.push({
				el: row,
				nameLower: (row.getAttribute(cfg.nameAttr) || "").toLowerCase(),
				tagMap: tagMap,
				crIdx: crIdx,
				visible: true
			});
		}

		function getGroupState(name) {
			var cbs = doc.getElementsByName(name);
			var res = [];
			for (var k = 0; k < cbs.length; k++) {
				if (cbs[k].checked) res.push(trimStr(cbs[k].value));
			}
			return { selected: res, total: cbs.length };
		}

		function getChecked(name) {
			return getGroupState(name).selected;
		}

		function matchAny(tagMap, selected) {
			for (var k = 0; k < selected.length; k++) {
				if (tagMap[selected[k]]) return true;
			}
			return false;
		}

		function matchAll(tagMap, selected) {
			for (var k = 0; k < selected.length; k++) {
				if (!tagMap[selected[k]]) return false;
			}
			return true;
		}

		function runSearch() {
			var inputEl = doc.getElementById("input");
			var kw = trimStr(inputEl ? inputEl.value : "").toLowerCase();
			var anyGroups = cfg.anyGroups || [];
			var allGroups = cfg.allGroups || [];

			var anySelected = [];
			var emptyGroup = false;
			var g, st;
			for (g = 0; g < anyGroups.length; g++) {
				st = getGroupState(anyGroups[g]);
				if (st.total > 0 && st.selected.length === 0) {
					emptyGroup = true;
					break;
				}
				// 某组全选时跳过该组限制，避免少数缺字段数据（如 2014 无属性背景）被误隐藏
				if (st.selected.length < st.total) {
					anySelected.push(st.selected);
				}
			}

			var allSelected = [];
			for (g = 0; g < allGroups.length; g++) {
				allSelected.push(getChecked(allGroups[g]));
			}

			var minCR = 0, maxCR = 33;
			if (cfg.hasCR) {
				var minSel = doc.getElementById("crMinSelect");
				var maxSel = doc.getElementById("crMaxSelect");
				if (minSel && maxSel) {
					minCR = parseInt(minSel.value, 10);
					maxCR = parseInt(maxSel.value, 10);
				}
			}

			var matchCount = 0;
			var changes = [];

			for (i = 0; i < items.length; i++) {
				var it = items[i];
				var ok = !emptyGroup;
				if (ok && kw !== "" && it.nameLower.indexOf(kw) === -1) ok = false;
				if (ok && cfg.hasCR && (it.crIdx < minCR || it.crIdx > maxCR)) ok = false;

				if (ok) {
					for (g = 0; g < anySelected.length; g++) {
						if (!matchAny(it.tagMap, anySelected[g])) {
							ok = false;
							break;
						}
					}
				}
				if (ok) {
					for (g = 0; g < allSelected.length; g++) {
						if (allSelected[g].length && !matchAll(it.tagMap, allSelected[g])) {
							ok = false;
							break;
						}
					}
				}

				if (ok) matchCount++;
				if (ok !== it.visible) {
					it.visible = ok;
					changes.push(it);
				}
			}

			var batch = changes.length > 20;
			if (batch) table.style.display = "none";
			for (i = 0; i < changes.length; i++) {
				changes[i].el.style.display = changes[i].visible ? "" : "none";
			}
			if (batch) table.style.display = "";

			var counter = doc.getElementById("resultCount");
			if (counter) {
				counter.innerText = "匹配 " + matchCount + " / " + items.length + " 条" +
					(emptyGroup ? "（提示：存在未勾选任何项的筛选组）" : "");
			}
		}

		win.search = runSearch;

		win.select_all = function (typeName) {
			var cb = doc.getElementsByName(typeName);
			var allSelected = true;
			for (var k = 0; k < cb.length; k++) {
				if (!cb[k].checked) {
					allSelected = false;
					break;
				}
			}
			for (k = 0; k < cb.length; k++) {
				cb[k].checked = !allSelected;
			}
			runSearch();
		};

		win.updateCRValues = function () {
			var minSelect = doc.getElementById("crMinSelect");
			var maxSelect = doc.getElementById("crMaxSelect");
			if (!minSelect || !maxSelect) return;
			var minIndex = parseInt(minSelect.value, 10);
			var maxIndex = parseInt(maxSelect.value, 10);
			if (minIndex > maxIndex) {
				if (minSelect === doc.activeElement) {
					maxSelect.value = minIndex;
				} else {
					minSelect.value = maxIndex;
				}
			}
			runSearch();
		};

		win.resetFilters = function () {
			var inputEl = doc.getElementById("input");
			if (inputEl) inputEl.value = "";
			var anyGroups = cfg.anyGroups || [];
			var allGroups = cfg.allGroups || [];
			var g, k, cbs;
			for (g = 0; g < anyGroups.length; g++) {
				cbs = doc.getElementsByName(anyGroups[g]);
				for (k = 0; k < cbs.length; k++) cbs[k].checked = true;
			}
			for (g = 0; g < allGroups.length; g++) {
				cbs = doc.getElementsByName(allGroups[g]);
				for (k = 0; k < cbs.length; k++) cbs[k].checked = false;
			}
			if (cfg.hasCR) {
				var minSel = doc.getElementById("crMinSelect");
				var maxSel = doc.getElementById("crMaxSelect");
				if (minSel) minSel.value = "0";
				if (maxSel) maxSel.value = "33";
			}
			runSearch();
		};

		var inputEl = doc.getElementById("input");
		var timer = null;
		if (inputEl) {
			inputEl.onkeydown = function (e) {
				e = e || win.event;
				if (e.keyCode === 13) {
					if (timer) clearTimeout(timer);
					runSearch();
					return false;
				}
			};
			inputEl.onkeyup = function () {
				if (timer) clearTimeout(timer);
				timer = setTimeout(runSearch, 180);
			};
		}

		var filterDiv = doc.getElementById("filterDiv");
		if (filterDiv) {
			var allInputs = filterDiv.getElementsByTagName("input");
			for (i = 0; i < allInputs.length; i++) {
				if (allInputs[i].type === "checkbox") {
					allInputs[i].onclick = runSearch;
				}
			}
		}

		runSearch();
	};
})(window, document);
