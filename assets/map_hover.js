const map = document.getElementById('{plot_id}');
const card = document.createElement('div');
card.className = 'country-card';
card.hidden = true;
document.body.appendChild(card);

const detailLine = (text, tag = 'span') => {
    const line = document.createElement(tag);
    line.textContent = text;
    return line;
};

const colors = ['#286449', '#69a37a', '#396d7a', '#a8c788', '#c4d2cb'];
const euro = new Intl.NumberFormat('en-IE', {
    style: 'currency', currency: 'EUR', maximumFractionDigits: 0,
});
const percent = new Intl.NumberFormat('en', {
    style: 'percent', maximumFractionDigits: 1,
});

function addSectorBreakdown(sectors, pieAvailable) {
    card.append(detailLine('Funding by sector', 'strong'));
    const total = sectors.reduce((sum, [, value]) => sum + value, 0);
    if (pieAvailable) {
        let start = 0;
        const stops = sectors.map(([, value], index) => {
            const end = start + (value / total) * 100;
            const stop = colors[index] + ' ' + start + '% ' + end + '%';
            start = end;
            return stop;
        });
        const pie = detailLine('');
        pie.className = 'funding-pie';
        pie.style.background = 'conic-gradient(' + stops.join(', ') + ')';
        pie.setAttribute('aria-hidden', 'true');
        card.append(pie);
    }
    const legend = document.createElement('ul');
    sectors.forEach(([name, value], index) => {
        const item = detailLine(name + ' · ' + (pieAvailable ? percent.format(value / total) : euro.format(value)), 'li');
        if (pieAvailable) item.style.setProperty('--swatch', colors[index]);
        legend.append(item);
    });
    card.append(legend);
}

function showCountry(event) {
    const point = event.points[0];
    const country = detailLine(point.location, 'strong');
    card.replaceChildren(country);
    if (!point.customdata) {
        card.append(detailLine('No records for this year'));
    } else {
        const [count, sectors, pieAvailable] = point.customdata;
        card.append(detailLine(euro.format(point.z)), detailLine(
            count + (count === 1 ? ' company' : ' companies')
        ));
        addSectorBreakdown(sectors, pieAvailable);
    }
    card.hidden = false;
    const pointer = event.event;
    const x = pointer?.clientX ?? 12;
    const y = pointer?.clientY ?? 12;
    const left = x + 14 + card.offsetWidth <= innerWidth ? x + 14 : x - 14 - card.offsetWidth;
    card.style.left = Math.max(0, left) + 'px';
    card.style.top = Math.max(0, Math.min(y + 12, innerHeight - card.offsetHeight - 4)) + 'px';
}

map.on('plotly_hover', showCountry);
map.on('plotly_click', showCountry);
map.on('plotly_unhover', () => { card.hidden = true; });
map.addEventListener('pointerleave', () => { card.hidden = true; });
