const form = document.querySelector("#choices-form");
const classmates = document.querySelector("#classmate");
const rankedChoices = document.querySelector("#ranked-choices");
const emptyMessage = document.querySelector("#no-choices");
const maxPreferences = Number(form.dataset.maxPreferences);
let draggedChoice = null;

function updateDropdown() {
    const selectedIds = new Set(
        Array.from(rankedChoices.querySelectorAll("input"), input => input.value)
    );
    for (const option of classmates.options) {
        option.disabled = selectedIds.has(option.value);
    }
    classmates.disabled = selectedIds.size >= maxPreferences;
    emptyMessage.hidden = selectedIds.size > 0;
}

classmates.addEventListener("change", () => {
    const option = classmates.selectedOptions[0];
    if (!option?.value || option.disabled || rankedChoices.children.length >= maxPreferences) {
        return;
    }

    const choice = document.createElement("li");
    choice.draggable = true;
    const row = document.createElement("div");
    row.className = "choice-row";
    const name = document.createElement("span");
    name.textContent = option.textContent;
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = "choices";
    input.value = option.value;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Remove ${option.textContent}`);
    row.append(name, input, remove);
    choice.append(row);
    rankedChoices.append(choice);
    classmates.value = "";
    updateDropdown();
});

rankedChoices.addEventListener("click", event => {
    const remove = event.target.closest("button");
    if (remove) {
        remove.closest("li").remove();
        updateDropdown();
        classmates.focus();
    }
});

rankedChoices.addEventListener("dragstart", event => {
    draggedChoice = event.target.closest("li");
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", draggedChoice.querySelector("input").value);
});

rankedChoices.addEventListener("dragover", event => {
    if (draggedChoice && event.target.closest("li")) {
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
    }
});

rankedChoices.addEventListener("drop", event => {
    const target = event.target.closest("li");
    if (!draggedChoice || !target || target === draggedChoice) {
        return;
    }

    event.preventDefault();
    const choices = Array.from(rankedChoices.children);
    if (choices.indexOf(draggedChoice) < choices.indexOf(target)) {
        target.after(draggedChoice);
    } else {
        target.before(draggedChoice);
    }
});

rankedChoices.addEventListener("dragend", () => {
    draggedChoice = null;
});

updateDropdown();
