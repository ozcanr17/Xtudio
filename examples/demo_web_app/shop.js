"use strict";
const products = [
    {id:"mavi-kupa", name:"Seramik kupa mavi", price:149, color:"#3c6fd1"},
    {id:"beyaz-kupa", name:"Seramik kupa beyaz", price:129, color:"#cfd4dc"},
    {id:"defter", name:"Çizgili defter", price:85, color:"#d9a441"},
    {id:"canta", name:"Bez çanta", price:210, color:"#5d9c72"},
    {id:"lamba", name:"Masa lambası", price:640, color:"#b45f56"}];
const q = selector => document.querySelector(selector), query = new URLSearchParams(location.search);
const money = value => value + " TL";
const picture = color => "data:image/svg+xml," + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="160" height="120"><rect width="160" height="120" fill="${color}"/><circle cx="80" cy="60" r="32" fill="#fff"/></svg>`);
const fold = text => text.toLocaleLowerCase("tr");
function list() {
    const term = (query.get("q") || "").trim(), order = q("[data-testid=sort]").value;
    const found = products.filter(item => fold(term).split(/\s+/).every(word => fold(item.name).includes(word)));
    found.sort((a, b) => order === "low" ? a.price-b.price : order === "high" ? b.price-a.price : a.name.localeCompare(b.name, "tr"));
    q("#products").replaceChildren(...found.map(item => {
        const row = document.createElement("li"), link = document.createElement("a"), image = new Image(80, 60);
        link.href = "product.html?id=" + item.id;
        link.dataset.testid = "product-" + item.id;
        link.textContent = item.name;
        image.src = picture(item.color);
        image.alt = item.name + " görseli";
        row.append(image, link, " " + money(item.price));
        return row;
    }));
    q("#count").textContent = found.length ? found.length + " ürün bulundu" : "Ürün bulunamadı";
    if (term) {
        q("#title").textContent = "Arama sonuçları";
        document.title = "Arama sonuçları · Örnek Mağaza";
        q("[data-testid=search]").value = term;
    }
}
if (q("#search")) {
    q("[data-testid=sort]").onchange = list;
    list();
    if (query.has("cookies")) q("#cookies").show();
    for (const choice of q("#cookies").querySelectorAll("button")) choice.onclick = () => q("#cookies").close();
} else {
    const item = products.find(entry => entry.id === query.get("id")) || products[0];
    document.title = item.name + " · Örnek Mağaza";
    q("#name").textContent = item.name;
    q("#price").textContent = money(item.price);
    q("#photo").src = picture(item.color);
    q("#photo").alt = item.name + " görseli";
    q("#add").onclick = () => setTimeout(() => { q("#cart").textContent = `Sepette ${q("#amount").value} ürün var`; }, 350);
}
