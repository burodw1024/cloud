(() => {
  const form = document.getElementById('policyForm');
  if (!form) return;
  const field = key => form.elements.namedItem(key);
  function show(box, visible) {
    box.hidden = !visible;
    box.querySelectorAll('input,select,button').forEach(el => el.disabled = !visible);
  }
  function refresh() {
    const audience = field('target').value;
    const allow = field('effect').value === 'allow';
    form.querySelectorAll('[data-for]').forEach(el => show(el, el.dataset.for.split(' ').includes(audience)));
    show(form.querySelector('[data-allow]'), allow);
    if (!allow) field('scope').value = 'none';
    form.querySelectorAll('[data-level]').forEach(el => show(el, allow && el.dataset.level === field('scope').value));
  }
  form.querySelectorAll('[data-search]').forEach(select => {
    const title = select.parentElement.firstChild.textContent.trim();
    const search = document.createElement('input');
    search.type = 'search';
    search.placeholder = 'Search ' + title.toLowerCase();
    search.setAttribute('aria-label', search.placeholder);
    select.setAttribute('aria-label',title);
    const options = Array.from(select.options);
    if (!select.multiple) {
      select.before(search);
      search.oninput = () => {
        const query = search.value.trim().toLowerCase();
        select.replaceChildren(...options.filter(o => !o.value || o.text.toLowerCase().includes(query)));
        select.value = '';
      };
      return;
    }
    const panel = document.createElement('details');
    const summary = document.createElement('summary');
    const list = document.createElement('div');
    list.className = 'choices';
    panel.append(summary, search, list);
    const update = () => {
      const picked = Array.from(select.selectedOptions);
      summary.textContent = picked.length ? picked.map(o => o.text).join(', ') : 'Choose '+title.toLowerCase();
    };
    for (const option of options) {
      const label = document.createElement('label');
      const box = document.createElement('input');
      box.type='checkbox';
      box.checked=option.selected;
      box.onchange=() => {option.selected=box.checked; update();};
      label.append(box, document.createTextNode(' '+option.text));
      list.append(label);
    }
    search.oninput=() => {
      for (const label of list.children) label.hidden=!label.textContent.toLowerCase().includes(search.value.trim().toLowerCase());
    };
    select.hidden=true;
    select.parentElement.after(panel);
    update();
  });
  form.addEventListener('change', refresh);
  form.addEventListener('keydown', e => {if(e.target.type==='search' && e.key==='Enter') e.preventDefault();});
  refresh();
})();
