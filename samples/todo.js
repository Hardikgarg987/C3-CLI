/* todo.js */
"use strict";
/**
 * Best‑in‑class Todo application.
 * Features:
 *  • Add, edit, toggle, delete todos
 *  • Persist to localStorage (survives page reloads)
 *  • Filter view (All / Active / Completed)
 *  • Clear completed button
 *  • Keyboard shortcuts (Enter to add, Escape to cancel edit)
 *  • Accessible markup (ARIA roles & attributes)
 */

(() => {
  const STORAGE_KEY = "c3_todo_items";

  /** Load todos from localStorage or return empty array */
  const loadTodos = () => {
    try {
      const data = localStorage.getItem(STORAGE_KEY);
      return data ? JSON.parse(data) : [];
    } catch (e) {
      console.error("Failed to parse stored todos", e);
      return [];
    }
  };

  /** Save todos array to localStorage */
  const saveTodos = (todos) => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(todos));
  };

  /** Render the todo list based on current filter */
  const render = () => {
    const filter = document.querySelector("input[name='filter']:checked").value;
    const filtered = todos.filter((t) => {
      if (filter === "all") return true;
      if (filter === "active") return !t.completed;
      if (filter === "completed") return t.completed;
    });
    todoList.innerHTML = "";
    filtered.forEach((todo) => {
      const li = document.createElement("li");
      li.dataset.id = todo.id;
      li.className = todo.completed ? "completed" : "";

      const span = document.createElement("span");
      span.className = "todo-text";
      span.textContent = todo.text;
      span.setAttribute("tabindex", "0");
      span.setAttribute("role", "button");
      span.setAttribute("aria-pressed", todo.completed);
      // click or Enter toggles completed
      span.addEventListener("click", () => toggleTodo(todo.id));
      span.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          toggleTodo(todo.id);
        }
        if (e.key === "Delete") {
          e.preventDefault();
          deleteTodo(todo.id);
        }
      });

      // double click to edit
      span.addEventListener("dblclick", () => editTodo(todo.id, span));

      const deleteBtn = document.createElement("button");
      deleteBtn.className = "delete-btn";
      deleteBtn.setAttribute("aria-label", "Delete todo");
      deleteBtn.innerHTML = "&#x2715;"; // ✕
      deleteBtn.addEventListener("click", () => deleteTodo(todo.id));

      li.appendChild(span);
      li.appendChild(deleteBtn);
      todoList.appendChild(li);
    });
    updateStats();
  };

  const updateStats = () => {
    const remaining = todos.filter((t) => !t.completed).length;
    const stats = document.getElementById("todo-stats");
    if (stats) {
      stats.textContent = `${remaining} item${remaining !== 1 ? "s" : ""} left`;
    }
  };

  /** Add a new todo */
  const addTodo = (text) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    const todo = {
      id: Date.now().toString(),
      text: trimmed,
      completed: false,
    };
    todos.push(todo);
    saveTodos(todos);
    render();
    todoInput.value = "";
    todoInput.focus();
  };

  /** Toggle completed state */
  const toggleTodo = (id) => {
    const todo = todos.find((t) => t.id === id);
    if (!todo) return;
    todo.completed = !todo.completed;
    saveTodos(todos);
    render();
  };

  /** Delete a todo */
  const deleteTodo = (id) => {
    todos = todos.filter((t) => t.id !== id);
    saveTodos(todos);
    render();
  };

  /** Inline edit */
  const editTodo = (id, spanEl) => {
    const todo = todos.find((t) => t.id === id);
    if (!todo) return;
    const input = document.createElement("input");
    input.type = "text";
    input.value = todo.text;
    input.className = "edit-input";
    input.style.flex = "1";
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        commitEdit();
      } else if (e.key === "Escape") {
        e.preventDefault();
        cancelEdit();
      }
    });
    input.addEventListener("blur", commitEdit);

    const commitEdit = () => {
      const newVal = input.value.trim();
      if (newVal) {
        todo.text = newVal;
        saveTodos(todos);
      }
      render();
    };
    const cancelEdit = () => {
      render();
    };
    spanEl.replaceWith(input);
    input.focus();
    input.select();
  };

  /** Clear completed todos */
  const clearCompleted = () => {
    todos = todos.filter((t) => !t.completed);
    saveTodos(todos);
    render();
  };

  /** Event listeners */
  const todoForm = document.getElementById("todo-form");
  const todoInput = document.getElementById("todo-input");
  const todoList = document.getElementById("todo-list");

  let todos = loadTodos();

  // Form submission
  todoForm.addEventListener("submit", (e) => {
    e.preventDefault();
    addTodo(todoInput.value);
  });

  // Filter change handling (delegated to a container we add below)
  const filterContainer = document.createElement("div");
  filterContainer.className = "filter-container";
  filterContainer.innerHTML = `
    <label><input type="radio" name="filter" value="all" checked> All</label>
    <label><input type="radio" name="filter" value="active"> Active</label>
    <label><input type="radio" name="filter" value="completed"> Completed</label>
    <button id="clear-completed" type="button">Clear Completed</button>
    <span id="todo-stats" class="todo-stats"></span>
  `;
  document.querySelector(".container").appendChild(filterContainer);

  filterContainer.addEventListener("change", (e) => {
    if (e.target.name === "filter") {
      render();
    }
  });

  document.getElementById("clear-completed").addEventListener("click", clearCompleted);

  // Initial render
  render();
})();
