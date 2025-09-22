const web_url = "http://127.0.0.1:5000/";
let is_flag = false;

const escapeHtml = (str) => {
    if (str == null) return "";
    return String(str)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
};

const blank_grid_handler = () => {

}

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

    document.querySelectorAll(".field-grid").forEach((grid) => {
        grid.addEventListener("click", async () => {
            if (!grid.disable) {
                req = await fetch(web_url + "dig", {
                    headers: {
                        "Content-Type": "application/json",
                    },
                    method: "POST",
                    body: JSON.stringify({
                        flag: is_flag,
                        row: grid.getAttribute("row-id"),
                        column: grid.getAttribute("column-id")
                    })
                });
                res = await req.json();

                if (!is_flag && grid.innerHTML !== "🚩") {
                    if (res.grid_val === 'B') {
                        grid.innerHTML = "💣";
                    } else if (res.grid_val > 0) {
                        grid.innerHTML = res.grid_val;
                    } else {
                        grid.innerHTML = " ";
                    }
                    grid.style.background = "#ffffffff";
                    grid.disable = true;
                } else {
                    if (grid.innerHTML !== "🚩") {
                        grid.innerHTML = "🚩";
                    } else {
                        grid.innerHTML = " ";
                    }
                }
                console.log(res);
            }
        });
    });
};
