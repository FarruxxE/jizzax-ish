(function () {
    function normalize(s) {
        return (s || '')
            .toLowerCase()
            .replace(/[‘’ʻʼʽ`´]/g, "'")
            .trim();
    }

    function enhance(select) {
        if (select.dataset.enhanced) return;
        select.dataset.enhanced = '1';
        select.classList.add('sr-only');

        var wrapper = document.createElement('div');
        wrapper.className = 'relative';
        wrapper.style.position = 'relative';
        select.parentNode.insertBefore(wrapper, select);
        wrapper.appendChild(select);

        var button = document.createElement('button');
        button.type = 'button';
        button.className = 'mt-1.5 w-full rounded-xl border border-ink-900/10 px-4 py-2.5 text-sm text-left flex items-center justify-between bg-white';
        wrapper.appendChild(button);

        var panel = document.createElement('div');
        panel.className = 'hidden rounded-xl border border-ink-900/10 bg-white shadow-lg';
        panel.style.cssText = 'position:absolute;z-index:20;margin-top:4px;width:100%;left:0;';

        var searchWrap = document.createElement('div');
        searchWrap.className = 'p-2 border-b border-ink-900/10';
        var search = document.createElement('input');
        search.type = 'text';
        search.autocomplete = 'off';
        search.placeholder = 'Qidirish...';
        search.className = 'w-full rounded-lg border border-ink-900/10 px-3 py-2 text-sm';
        searchWrap.appendChild(search);

        var list = document.createElement('div');
        list.className = 'py-1';
        list.style.cssText = 'overflow-y:auto;max-height:224px;';

        panel.appendChild(searchWrap);
        panel.appendChild(list);
        wrapper.appendChild(panel);

        // Snapshot each option's searchable text once (label + keywords), normalized.
        var entries = Array.prototype.slice.call(select.options).map(function (opt) {
            var keywords = opt.getAttribute('data-keywords') || '';
            return {
                opt: opt,
                label: opt.textContent,
                haystack: normalize(opt.textContent + ' ' + keywords),
            };
        });

        function renderLabel() {
            var opt = select.options[select.selectedIndex];
            var hasValue = opt && opt.value;
            button.innerHTML = '<span class="' + (hasValue ? 'text-ink-900' : 'text-ink-400') + '">'
                + (hasValue ? opt.textContent : (select.getAttribute('data-placeholder') || 'Tanlang'))
                + '</span><span class="text-ink-400 ml-2">▾</span>';
        }

        function renderList(filter) {
            list.innerHTML = '';
            var terms = normalize(filter).split(/\s+/).filter(Boolean);
            var shown = 0;
            entries.forEach(function (entry) {
                if (!entry.opt.value) return;
                var matches = terms.every(function (term) { return entry.haystack.indexOf(term) !== -1; });
                if (!matches) return;
                shown++;
                var item = document.createElement('button');
                item.type = 'button';
                var active = entry.opt.value === select.value;
                item.className = 'w-full text-left px-4 py-2.5 text-sm hover:bg-brand-50 transition-colors '
                    + (active ? 'bg-brand-50 font-semibold text-brand-700' : 'text-ink-700');
                item.textContent = entry.label;
                item.addEventListener('click', function () {
                    select.value = entry.opt.value;
                    select.dispatchEvent(new Event('change'));
                    renderLabel();
                    closePanel();
                });
                list.appendChild(item);
            });
            if (!shown) {
                var empty = document.createElement('p');
                empty.className = 'px-4 py-3 text-sm text-ink-400';
                empty.textContent = 'Topilmadi';
                list.appendChild(empty);
            }
        }

        function openPanel() {
            panel.classList.remove('hidden');
            search.value = '';
            renderList('');
            search.focus();
        }
        function closePanel() {
            panel.classList.add('hidden');
        }

        button.addEventListener('click', function () {
            if (panel.classList.contains('hidden')) openPanel(); else closePanel();
        });
        search.addEventListener('input', function () { renderList(search.value); });
        document.addEventListener('click', function (e) {
            if (!wrapper.contains(e.target)) closePanel();
        });
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape') closePanel();
        });

        renderLabel();
    }

    document.querySelectorAll('select[data-searchable]').forEach(enhance);
})();
