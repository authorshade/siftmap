"use strict";

const STRINGS = {
  en: {
    folder: "Folder to scan, for example D:\\Documents",
    browse: "Browse", scan: "Scan", options: "Options", undo: "Undo move",
    switchLanguage: "Türkçe", otherLanguage: "TR",
    optHidden: "Include hidden files", optRepos: "Include git repositories",
    optReposNote: "Repositories are skipped because removing a repeated file from a project can break it.",
    textSlider: "Text similarity", imageSlider: "Image similarity",
    singles: "Show unrelated files", fit: "Fit to view",
    collect: "Move to a new folder", trash: "Move to trash", clear: "Clear selection",
    pickFolder: "Choose a folder", useFolder: "Use this folder", cancel: "Cancel", up: "Up one level",
    emptyFolder: "No folders in here",
    folderName: "Folder name",
    welcome: "Pick a folder to map",
    welcomeText: "Files stay where they are until you move or delete something yourself. Nothing leaves this computer.",
    noLinks: "No related files at this setting",
    noLinksText: "Lower the similarity sliders to see weaker links.",
    noFiles: "This folder has no files to show",
    phase_listing: "Listing files", phase_hashing: "Looking for exact copies",
    phase_reading: "Reading contents", phase_comparing: "Comparing",
    clusters: n => `Clusters (${n})`, duplicates: n => `Copies (${n})`,
    files: n => n === 1 ? "1 file" : `${n} files`,
    wasted: s => `${s} in extra copies`,
    statLine: (single, unreadable) => `${single} unrelated` + (unreadable ? `, ${unreadable} unreadable` : ""),
    skipped: n => `${n} skipped`,
    hiddenClusters: n => `${n} clusters are not drawn to keep the map usable.`,
    wordsOnly: "Texts are compared by shared words. The language model finds more, it is a one-time download of about 230 MB.",
    getModel: "Download model", modelDownloading: "Downloading the model...",
    modelReady: "Model ready. Scan again to use it.", rescan: "Scan again", modelFailed: "The model could not be downloaded.",
    noDuplicates: "No exact copies found.",
    selectExtras: "Select all extra copies", keep: "keep",
    copiesOf: (n, s) => `${n} copies, ${s} each`,
    selected: (n, s) => `${n} selected, ${s}`,
    select: "Select", deselect: "Deselect", reveal: "Show in folder", close: "Close",
    related: "Related files", contents: "Contents", unreadable: "Could not be read",
    exactCopy: "exact copy", inCluster: "Cluster",
    trashTitle: n => n === 1 ? "Move this file to the trash?" : `Move ${n} files to the trash?`,
    trashText: s => `${s} in total. You can restore them from the trash.`,
    lastCopyTitle: "No copy would be left",
    lastCopyText: "You selected every copy of these files. Move them all to the trash anyway?",
    trashAll: "Move all to trash",
    collectTitle: n => n === 1 ? "Move 1 file to a new folder" : `Move ${n} files to a new folder`,
    collectText: root => `The folder will be created in ${root}`,
    move: "Move", more: n => `and ${n} more`,
    trashed: n => n === 1 ? "1 file moved to the trash" : `${n} files moved to the trash`,
    moved: (n, f) => `${n === 1 ? "1 file" : n + " files"} moved to ${f}`,
    undone: n => n === 1 ? "1 file moved back" : `${n} files moved back`,
    failedTitle: n => n === 1 ? "1 file was left alone" : `${n} files were left alone`,
    ok: "OK", failed: "That did not work", offline: "siftmap is not running any more",
    kind_document: "Document", kind_code: "Code", kind_image: "Image", kind_other: "Other",
    edge_duplicate: "Exact copy", edge_text: "Similar text", edge_image: "Similar image",
  },
  tr: {
    folder: "Taranacak klasör, örneğin D:\\Belgeler",
    browse: "Gözat", scan: "Tara", options: "Seçenekler", undo: "Taşımayı geri al",
    switchLanguage: "English", otherLanguage: "EN",
    optHidden: "Gizli dosyaları da tara", optRepos: "Git depolarını da tara",
    optReposNote: "Bir projeden tekrar eden dosyayı silmek projeyi bozabileceği için depolar atlanır.",
    textSlider: "Metin benzerliği", imageSlider: "Görsel benzerliği",
    singles: "İlişkisiz dosyaları göster", fit: "Ekrana sığdır",
    collect: "Yeni klasöre taşı", trash: "Çöpe taşı", clear: "Seçimi kaldır",
    pickFolder: "Klasör seç", useFolder: "Bu klasörü kullan", cancel: "Vazgeç", up: "Üst klasör",
    emptyFolder: "Burada klasör yok",
    folderName: "Klasör adı",
    welcome: "Haritasını çıkarmak için bir klasör seç",
    welcomeText: "Sen taşımadıkça ya da silmedikçe dosyalar yerinde kalır. Hiçbir şey bu bilgisayardan çıkmaz.",
    noLinks: "Bu ayarda ilişkili dosya yok",
    noLinksText: "Daha zayıf bağları görmek için benzerlik ayarlarını düşür.",
    noFiles: "Bu klasörde gösterilecek dosya yok",
    phase_listing: "Dosyalar listeleniyor", phase_hashing: "Birebir kopyalar aranıyor",
    phase_reading: "İçerikler okunuyor", phase_comparing: "Karşılaştırılıyor",
    clusters: n => `Kümeler (${n})`, duplicates: n => `Kopyalar (${n})`,
    files: n => `${n} dosya`,
    wasted: s => `Fazla kopyalar ${s} yer tutuyor`,
    statLine: (single, unreadable) => `${single} ilişkisiz` + (unreadable ? `, ${unreadable} okunamadı` : ""),
    skipped: n => `${n} atlandı`,
    hiddenClusters: n => `Harita kullanılabilir kalsın diye ${n} küme çizilmedi.`,
    wordsOnly: "Metinler ortak kelimelere göre karşılaştırılıyor. Dil modeli daha fazlasını bulur, bir kez yaklaşık 230 MB indirilir.",
    getModel: "Modeli indir", modelDownloading: "Model indiriliyor...",
    modelReady: "Model hazır. Kullanmak için yeniden tara.", rescan: "Yeniden tara", modelFailed: "Model indirilemedi.",
    noDuplicates: "Birebir kopya bulunmadı.",
    selectExtras: "Fazla kopyaların hepsini seç", keep: "kalsın",
    copiesOf: (n, s) => `${n} kopya, her biri ${s}`,
    selected: (n, s) => `${n} dosya seçili, ${s}`,
    select: "Seç", deselect: "Seçimden çıkar", reveal: "Klasörde göster", close: "Kapat",
    related: "İlişkili dosyalar", contents: "İçerik", unreadable: "Okunamadı",
    exactCopy: "birebir kopya", inCluster: "Küme",
    trashTitle: n => n === 1 ? "Bu dosya çöpe taşınsın mı?" : `${n} dosya çöpe taşınsın mı?`,
    trashText: s => `Toplam ${s}. Çöp kutusundan geri alabilirsin.`,
    lastCopyTitle: "Geriye kopya kalmayacak",
    lastCopyText: "Bu dosyaların bütün kopyalarını seçtin. Yine de hepsi çöpe taşınsın mı?",
    trashAll: "Hepsini çöpe taşı",
    collectTitle: n => `${n} dosyayı yeni klasöre taşı`,
    collectText: root => `Klasör şurada oluşturulacak: ${root}`,
    move: "Taşı", more: n => `ve ${n} dosya daha`,
    trashed: n => `${n} dosya çöpe taşındı`,
    moved: (n, f) => `${n} dosya taşındı: ${f}`,
    undone: n => `${n} dosya eski yerine döndü`,
    failedTitle: n => `${n} dosyaya dokunulmadı`,
    ok: "Tamam", failed: "İşlem yapılamadı", offline: "siftmap artık çalışmıyor",
    kind_document: "Belge", kind_code: "Kod", kind_image: "Görsel", kind_other: "Diğer",
    edge_duplicate: "Birebir kopya", edge_text: "Benzer metin", edge_image: "Benzer görsel",
  },
};

// The server answers in English, these are the messages a user can run into.
const SERVER_TR = {
  "No folder given": "Klasör yazılmadı",
  "Use a full path": "Tam yol yaz",
  "A scan is already running": "Zaten bir tarama sürüyor",
  "Wait for the scan to finish": "Taramanın bitmesini bekle",
  "Nothing to undo": "Geri alınacak işlem yok",
  "Not a valid folder name": "Geçerli bir klasör adı değil",
  "No longer there": "Artık yerinde değil",
  "Outside the scanned folder": "Taranan klasörün dışında",
  "Changed since the scan": "Taramadan sonra değişmiş",
  "The old place is taken": "Eski yerinde başka bir dosya var",
  "This folder cannot be opened": "Bu klasör açılamıyor",
  "Folder not found": "Klasör bulunamadı",
  "This drive has no recycle bin, the file would be lost for good":
    "Bu sürücünün geri dönüşüm kutusu yok, dosya kalıcı olarak silinirdi",
  "The recycle bin is turned off for this drive": "Bu sürücüde geri dönüşüm kutusu kapalı",
  "The file is larger than the recycle bin, it would be lost for good":
    "Dosya geri dönüşüm kutusundan büyük, kalıcı olarak silinirdi",
  "The file is still there, it may be open in another program":
    "Dosya hâlâ yerinde, başka bir programda açık olabilir",
};

let language = localStorage.getItem("language")
  || (navigator.language.startsWith("tr") ? "tr" : "en");

function t(key, ...args) {
  const value = STRINGS[language][key];
  return typeof value === "function" ? value(...args) : value;
}

function serverText(message) {
  if (language !== "tr") return message;
  if (SERVER_TR[message]) return SERVER_TR[message];
  if (message.endsWith("is a system folder")) return `Sistem klasörü taranamaz: ${message.slice(0, -19)}`;
  if (message.startsWith("Folder not found: ")) return `Klasör bulunamadı: ${message.slice(18)}`;
  return message;
}

function translatePage() {
  document.documentElement.lang = language;
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = t(el.dataset.t);
  for (const el of document.querySelectorAll("[data-t-label]")) el.setAttribute("aria-label", t(el.dataset.tLabel));
  for (const el of document.querySelectorAll("[data-t-placeholder]")) el.placeholder = t(el.dataset.tPlaceholder);
  document.getElementById("language").textContent = t("otherLanguage");
}
