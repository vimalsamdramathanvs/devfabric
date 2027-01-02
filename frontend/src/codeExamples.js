export const EXAMPLE_CATEGORIES = [
  'API Handler',
  'Data Processing',
  'UI Component',
  'Algorithm',
];

export const CODE_EXAMPLES = [
  {
    id: 'python-api', language: 'python', category: 'API Handler', name: 'Health endpoint',
    code: `from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}`,
  },
  {
    id: 'python-data', language: 'python', category: 'Data Processing', name: 'Group scores',
    code: `from collections import defaultdict

def group_scores(records):
    groups = defaultdict(list)
    for record in records:
        groups[record["team"]].append(record["score"])
    return dict(groups)`,
  },
  {
    id: 'python-ui', language: 'python', category: 'UI Component', name: 'Text menu',
    code: `def render_menu(items, selected=0):
    return "\\n".join(
        f"{'>' if index == selected else ' '} {item}"
        for index, item in enumerate(items)
    )`,
  },
  {
    id: 'python-algorithm', language: 'python', category: 'Algorithm', name: 'Binary search',
    code: `def binary_search(values, target):
    left, right = 0, len(values) - 1
    while left <= right:
        mid = (left + right) // 2
        if values[mid] == target:
            return mid
        if values[mid] < target:
            left = mid + 1
        else:
            right = mid - 1
    return -1`,
  },
  {
    id: 'javascript-api', language: 'javascript', category: 'API Handler', name: 'JSON response',
    code: `export function healthHandler(req, res) {
  res.status(200).json({ status: "ok" });
}`,
  },
  {
    id: 'javascript-data', language: 'javascript', category: 'Data Processing', name: 'Active users',
    code: `export function filterActiveUsers(users = []) {
  return users.filter((user) => user.active);
}`,
  },
  {
    id: 'javascript-ui', language: 'javascript', category: 'UI Component', name: 'Toggle button',
    code: `export function createToggle(label) {
  const button = document.createElement("button");
  button.textContent = label;
  button.setAttribute("aria-pressed", "false");
  button.addEventListener("click", () => {
    const pressed = button.getAttribute("aria-pressed") === "true";
    button.setAttribute("aria-pressed", String(!pressed));
  });
  return button;
}`,
  },
  {
    id: 'javascript-algorithm', language: 'javascript', category: 'Algorithm', name: 'Binary search',
    code: `export function binarySearch(values, target) {
  let left = 0, right = values.length - 1;
  while (left <= right) {
    const mid = Math.floor((left + right) / 2);
    if (values[mid] === target) return mid;
    if (values[mid] < target) left = mid + 1;
    else right = mid - 1;
  }
  return -1;
}`,
  },
  {
    id: 'typescript-api', language: 'typescript', category: 'API Handler', name: 'Typed health response',
    code: `type Health = { status: "ok" };

export function health(): Health {
  return { status: "ok" };
}`,
  },
  {
    id: 'typescript-data', language: 'typescript', category: 'Data Processing', name: 'Pending tasks',
    code: `interface Task {
  id: number;
  title: string;
  done: boolean;
}

export function getPendingTasks(tasks: Task[]): Task[] {
  return tasks.filter((task) => !task.done);
}`,
  },
  {
    id: 'typescript-ui', language: 'typescript', category: 'UI Component', name: 'Typed button',
    code: `export function createButton(
  label: string, onClick: () => void
): HTMLButtonElement {
  const button = document.createElement("button");
  button.textContent = label;
  button.addEventListener("click", onClick);
  return button;
}`,
  },
  {
    id: 'typescript-algorithm', language: 'typescript', category: 'Algorithm', name: 'Unique values',
    code: `export function uniqueValues<T>(values: T[]): T[] {
  return [...new Set(values)];
}`,
  },
  {
    id: 'java-greeting', language: 'java', category: 'Data Processing', name: 'User greeting',
    code: `import java.util.List;

public class UserGreeting {
    public static String greetUser(String name) {
        if (name == "admin") {
            System.out.println("Admin login detected");
        }
        try {
            return "Hello, " + name.trim();
        } catch (Exception e) {
            return "Hello, Guest";
        }
    }
}`,
  },
  {
    id: 'cpp-buffer', language: 'cpp', category: 'Algorithm', name: 'Score buffer',
    code: `#include <iostream>
#include <cstring>

using namespace std;

int* createScoreBuffer(const char* label) {
    char buf[16];
    strcpy(buf, label);
    cout << "Buffer: " << buf << endl;
    return new int[4];
}`,
  },
  {
    id: 'go-port', language: 'go', category: 'API Handler', name: 'Parse port',
    code: `package main

import (
\t"fmt"
\t"strconv"
)

type User struct {
\tName string
}

func parsePort(raw string) int {
\tport, _ := strconv.Atoi(raw)
\tif port <= 0 {
\t\tpanic("invalid port")
\t}
\tfmt.Println("Using port:", port)
\treturn port
}`,
  },
];
