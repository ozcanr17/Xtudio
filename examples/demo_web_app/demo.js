"use strict";
const q = (value) => document.querySelector(value);
const signIn = q("#signin"), dashboard = q("#dashboard");
signIn.addEventListener("submit", event => {
    event.preventDefault();
    if (signIn.username.value.trim() && signIn.password.value === "demo") {
        signIn.hidden = true;
        signIn.style.display = "none";
        dashboard.hidden = false;
    } else {
        q("#login-error").hidden = false;
    }
});
if (location.hash === "#dashboard") {
    signIn.style.display = "none";
    dashboard.hidden = false;
}
q('[data-testid=apply]').onclick = () => {
    q('[data-testid=status]').textContent = "Applying";
    setTimeout(() => {
        q('[data-testid=status]').textContent = "Active";
        const toast = q("#toast");
        toast.textContent = "Settings applied";
        toast.hidden = false;
        setTimeout(() => { toast.hidden = true; }, 1600);
    }, 260);
};
q("#temporary").id = "temp-" + Math.floor(Date.now() / 11);
q("#delayed").onclick = () => setTimeout(() => {
    const mount = q("#panel-mount");
    mount.innerHTML = '<button data-testid="dynamic" type="button">Confirm delayed task</button>';
    mount.firstChild.onclick = () => { q('[data-testid=status]').textContent = "Confirmed"; };
}, 420);
q("#browser-dialog").onclick = () => confirm("Confirm operation?");
q("#popup").onclick = () => window.open("activity.html", "_blank");
const floating = q("#floating");
q("#open-window").onclick = () => floating.show();
q("#panel-close").onclick = () => floating.close();
let drag = null;
q("#drag-handle").addEventListener("pointerdown", event => {
    const bounds = floating.getBoundingClientRect();
    drag = {x:event.clientX-bounds.x, y:event.clientY-bounds.y};
    event.currentTarget.setPointerCapture(event.pointerId);
});
q("#drag-handle").addEventListener("pointermove", event => {
    if (!drag) return;
    floating.style.position = "fixed";
    floating.style.margin = "0";
    floating.style.left = Math.max(0, event.clientX-drag.x) + "px";
    floating.style.top = Math.max(0, event.clientY-drag.y) + "px";
});
q("#drag-handle").addEventListener("pointerup", () => { drag = null; });
q("#drag-handle").addEventListener("lostpointercapture", () => { drag = null; });
q("#sort").onclick = () => {
    const rows = q("#equipment");
    [...rows.children].reverse().forEach(row => rows.append(row));
};
q("#custom-trigger").onclick = () => {
    const zones = q("#custom-options");
    zones.hidden = !zones.hidden;
    q("#custom-trigger").setAttribute("aria-expanded", String(!zones.hidden));
};
for (const option of q("#custom-options").children) option.onclick = () => {
    q("#custom-trigger").textContent = option.textContent;
    q("#custom-trigger").click();
};
q("#context").oncontextmenu = event => {
    event.preventDefault();
    q("#context-menu").hidden = false;
};
q("#context-menu button").onclick = () => { q("#context-menu").hidden = true; };
q("#origin").ondragstart = event => event.dataTransfer.setData("text/plain", "Equipment moved");
q("#drop").ondragover = event => event.preventDefault();
q("#drop").ondrop = event => {
    event.preventDefault();
    q("#drop").textContent = event.dataTransfer.getData("text/plain");
};
function updateList() {
    const first = Math.floor(q("#virtual").scrollTop / 24);
    const holder = q("#virtual-content");
    holder.replaceChildren();
    for (let index = first; index < Math.min(200, first + 6); index++) {
        const item = document.createElement("div");
        item.setAttribute("role", "listitem");
        item.style.top = index * 24 + "px";
        item.textContent = "Equipment " + (index + 1);
        holder.append(item);
    }
}
q("#virtual").onscroll = updateList;
updateList();
q("#open-shadow").attachShadow({mode:"open"}).innerHTML = '<button data-testid="shadow-action">Open shadow action</button>';
q("#closed-shadow").attachShadow({mode:"closed"}).innerHTML = '<button>Closed shadow action</button>';

const canvas = q("canvas"), drawing = canvas.getContext("2d");
let moving = true, frame = 0;
q("#motion").onclick = () => {
    moving = !moving;
    q("#motion").textContent = moving ? "Pause motion" : "Resume motion";
};
function render() {
    if (moving) frame++;
    drawing.fillStyle = "#162539";
    drawing.fillRect(0, 0, canvas.width, canvas.height);
    drawing.strokeStyle = "#294663";
    for (let x = 10; x < canvas.width; x += 22) {
        drawing.beginPath(); drawing.moveTo(x, 0); drawing.lineTo(x, canvas.height); drawing.stroke();
    }
    const x = 220 + Math.round(Math.sin(frame / 40) * 92), y = 88 + Math.round(Math.cos(frame / 56) * 25);
    drawing.fillStyle = "#2bc59e";
    drawing.fillRect(x, y, 67, 46);
    drawing.strokeStyle = "#ecfafb";
    drawing.lineWidth = 4;
    drawing.beginPath(); drawing.moveTo(x+14,y+24); drawing.lineTo(x+27,y+35); drawing.lineTo(x+53,y+12); drawing.stroke();
    drawing.lineWidth = 1;
    requestAnimationFrame(render);
}
render();
function toneURL() {
    const sampleRate = 16000, count = sampleRate, buffer = new ArrayBuffer(44 + count * 2), view = new DataView(buffer);
    const ascii = (at, text) => Array.from(text).forEach((ch, i) => view.setUint8(at+i, ch.charCodeAt(0)));
    ascii(0, "RIFF"); view.setUint32(4, 36+count*2, true); ascii(8, "WAVEfmt ");
    view.setUint32(16,16,true); view.setUint16(20,1,true); view.setUint16(22,1,true);
    view.setUint32(24,sampleRate,true); view.setUint32(28,sampleRate*2,true);
    view.setUint16(32,2,true); view.setUint16(34,16,true); ascii(36,"data");
    view.setUint32(40,count*2,true);
    for(let i=0;i<count;i++) view.setInt16(44+i*2, Math.sin(i*2*Math.PI*440/sampleRate)*8000,true);
    return URL.createObjectURL(new Blob([buffer], {type:"audio/wav"}));
}
const speaker = q("audio");
q("#tone").onclick = () => {
    if (!speaker.src) speaker.src = toneURL();
    if (speaker.paused) speaker.play().catch(error => { q("#tone").textContent = error.name; });
    else speaker.pause();
};
