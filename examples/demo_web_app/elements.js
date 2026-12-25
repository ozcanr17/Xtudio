"use strict";
const q = selector => document.querySelector(selector), by = name => q(`[data-testid="${name}"]`);
by("mixed").indeterminate = true;
q("#form").onsubmit = event => { event.preventDefault(); by("form-status").textContent = "Gönderildi"; };
q("#form").onreset = () => { by("form-status").textContent = "Sıfırlandı"; };
by("input-button").onclick = () => { by("form-status").textContent = "Düğme çalıştı"; };
const tabs = [...document.querySelectorAll("[role=tab]")];
for (const tab of tabs) tab.onclick = () => tabs.forEach(item => {
    item.setAttribute("aria-selected", String(item === tab));
    q("#" + item.getAttribute("aria-controls")).hidden = item !== tab;
});
let page = 1;
const turn = change => { page += change; q("#page").textContent = page; by("previous").disabled = page === 1; by("next").disabled = page === 5; };
by("previous").onclick = () => turn(-1);
by("next").onclick = () => turn(1);
q("#tooltip").onmouseenter = () => { q("#tip").hidden = false; };
q("#tooltip").onmouseleave = () => { q("#tip").hidden = true; };
q("#alert").onclick = () => alert("Örnek uyarı");
q("#prompt").onclick = () => { q("#answer").textContent = prompt("Adınız?", "") || "Yanıt yok"; };
q("#late").onclick = () => setTimeout(() => { q("#late-mount").innerHTML = '<button data-testid="arrived">Geldi</button>'; }, 700);
q("#modal-open").onclick = () => q("#modal").showModal();
by("modal-confirm").onclick = () => q("#modal").close();
const addRows = () => { for (let i = 0; i < 15 && q("#feed").children.length < 60; i++) {
    const row = document.createElement("li"); row.textContent = "Kayıt " + (q("#feed").children.length + 1); q("#feed").append(row); } };
q("#feed").onscroll = event => { const box = event.target; if (box.scrollTop + box.clientHeight > box.scrollHeight - 30) addRows(); };
addRows();
function wave(seconds) {
    const rate = 8000, count = rate * seconds, view = new DataView(new ArrayBuffer(44 + count));
    const text = (at, value) => [...value].forEach((char, i) => view.setUint8(at + i, char.charCodeAt(0)));
    text(0, "RIFF"); view.setUint32(4, 36 + count, true); text(8, "WAVEfmt "); view.setUint32(16, 16, true);
    view.setUint16(20, 1, true); view.setUint16(22, 1, true); view.setUint32(24, rate, true); view.setUint32(28, rate, true);
    view.setUint16(32, 1, true); view.setUint16(34, 8, true); text(36, "data"); view.setUint32(40, count, true);
    for (let i = 0; i < count; i++) view.setUint8(44 + i, 128 + Math.round(Math.sin(i * 2 * Math.PI * 440 / rate) * 40));
    return URL.createObjectURL(new Blob([view.buffer], {type:"audio/wav"}));
}
by("audio").src = wave(12);
by("video").src = wave(12);
