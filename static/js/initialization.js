let is_flag = false;


const escapeHtml = (str) => {
    if (str == null)
        return "";
    return String(str)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
};


const initialization = () => {
    const current_tool = document.getElementById("tool");
    const switch_to_shovel_button = document.getElementById("shovel-btn");
    const switch_to_flag_button = document.getElementById("flag-btn");
    
    current_tool.innerHTML = "You are using: <b>Shovel</b>";
    switch_to_shovel_button.addEventListener("click", () => {
        current_tool.innerHTML = "You are using: <b>Shovel</b>";
        is_flag = false;
    });
    switch_to_flag_button.addEventListener("click", () => {
        current_tool.innerHTML = "You are using: <b>Flag</b>";
        is_flag = true;
    });
}