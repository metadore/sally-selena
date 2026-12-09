import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path


CATEGORIES = {
    "preferences",
    "education",
    "projects",
    "goals",
    "interests",
    "routines",
    "general",
}

SENSITIVE_PATTERNS = [
    r"\b(password|passwd|pin)\b",
    r"\b(api[_ -]?key|secret[_ -]?key|access[_ -]?token|auth[_ -]?token)\b",
    r"\b(account|login)\s*(password|credential|details)\b",
    r"\b(?:my )?(?:credit|debit) card\b",
]


class MemoryManager:
    def __init__(self, memory_file, max_memories=100):
        self.memory_file = Path(memory_file)
        self.max_memories = max_memories
        self.memories = []
        self.load()

    def _now(self):
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _backup(self, reason):
        if not self.memory_file.exists():
            return None
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = self.memory_file.with_name(
            f"{self.memory_file.stem}.{reason}.{timestamp}{self.memory_file.suffix}"
        )
        shutil.copy2(self.memory_file, backup)
        print(f"[MEMORY] Backup created: {backup.name}")
        return backup

    def _validate_memory(self, item):
        if not isinstance(item, dict):
            return None
        required = {"category", "key", "value"}
        if not required.issubset(item):
            return None
        category = str(item["category"]).strip().lower()
        key = str(item["key"]).strip().lower()
        value = str(item["value"]).strip()
        if category not in CATEGORIES or not key or not value:
            return None
        now = self._now()
        return {
            "id": str(item.get("id") or uuid.uuid4()),
            "category": category,
            "key": re.sub(r"[^a-z0-9]+", "_", key).strip("_") or "general",
            "value": value[:500],
            "source": str(item.get("source") or "manual"),
            "importance": max(
                1,
                min(5, int(item.get("importance", 3)))
                if str(item.get("importance", 3)).isdigit()
                else 3,
            ),
            "created_at": str(item.get("created_at") or now),
            "updated_at": str(item.get("updated_at") or now),
        }

    def _atomic_save(self, data):
        self.memory_file.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=".memory.",
            suffix=".tmp",
            dir=str(self.memory_file.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.memory_file)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)

    def save(self):
        if len(self.memories) > self.max_memories:
            self.memories = sorted(
                self.memories,
                key=lambda item: (
                    item["importance"],
                    item["updated_at"],
                ),
                reverse=True,
            )[:self.max_memories]
        payload = {"version": 2, "memories": self.memories}
        self._atomic_save(payload)
        print(f"[MEMORY] Persisted {len(self.memories)} memories.")

    def _infer_old_fact(self, fact):
        return self.extract_from_text(fact, source="migrated")

    def load(self):
        if not self.memory_file.exists():
            self.memories = []
            return
        try:
            raw = json.loads(self.memory_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            self._backup("corrupt")
            print("[MEMORY] Corrupted memory.json preserved in backup; starting with no loaded memories.")
            self.memories = []
            return
        except OSError as error:
            print(f"[MEMORY ERROR] Could not read memory.json: {error}")
            self.memories = []
            return

        if isinstance(raw, list):
            self._backup("pre_migration")
            for old_fact in raw:
                if not isinstance(old_fact, str):
                    continue
                extracted = self._infer_old_fact(old_fact)
                if extracted:
                    self._merge_or_add(extracted, save=False)
                else:
                    clean = old_fact.strip().rstrip(".!?").strip()
                    if clean and not self.is_sensitive(clean):
                        self._merge_or_add({
                            "category": "general",
                            "key": self._key_from_text(clean),
                            "value": clean,
                            "source": "migrated",
                            "importance": 3,
                        }, save=False)
            self.save()
            print("[MEMORY] Migrated old list-based memory.json to version 2.")
            return

        if not isinstance(raw, dict):
            self._backup("invalid")
            print("[MEMORY] Invalid memory.json structure preserved in backup.")
            self.memories = []
            return

        valid = []
        for item in raw.get("memories", []):
            validated = self._validate_memory(item)
            if validated:
                valid.append(validated)
        if len(valid) != len(raw.get("memories", [])) or raw.get("version") != 2:
            self._backup("invalid_entries")
        self.memories = valid[:self.max_memories]

    def is_sensitive(self, text):
        lowered = text.lower()
        return any(re.search(pattern, lowered, re.IGNORECASE) for pattern in SENSITIVE_PATTERNS)

    def _key_from_text(self, text):
        words = re.findall(r"[a-z0-9]+", text.lower())
        return "_".join(words[:5]) or "general"

    def _find_by_key(self, category, key):
        return next(
            (
                item for item in self.memories
                if item["category"] == category and item["key"] == key
            ),
            None,
        )

    def _merge_or_add(self, memory, save=True):
        if self.is_sensitive(memory["value"]):
            print("[MEMORY] Rejected sensitive information.")
            return False

        now = self._now()
        existing = self._find_by_key(memory["category"], memory["key"])

        if existing:
            old_value = existing["value"]
            new_value = memory["value"]
            if old_value.lower() == new_value.lower():
                print("[MEMORY] This memory is already saved.")
                return False

            if memory["key"].endswith("_list") or memory["category"] in {"education", "interests", "projects"}:
                parts = [part.strip() for part in re.split(r"\s*(?:,| and |&)\s*", old_value) if part.strip()]
                new_parts = [part.strip() for part in re.split(r"\s*(?:,| and |&)\s*", new_value) if part.strip()]
                merged = []
                for part in parts + new_parts:
                    if part.lower() not in {item.lower() for item in merged}:
                        merged.append(part)
                if len(merged) == len(parts):
                    print("[MEMORY] This memory is already saved.")
                    return False
                existing["value"] = ", ".join(merged)
                existing["source"] = "user_explicit"
                existing["updated_at"] = now
                if save:
                    self.save()
                print(f"[MEMORY] Updated: {existing['key']} = {existing['value']}")
                return True

            existing["value"] = new_value
            existing["source"] = "user_explicit"
            existing["updated_at"] = now
            if save:
                self.save()
            print(f"[MEMORY] Updated: {existing['key']} = {new_value}")
            return True

        if len(self.memories) >= self.max_memories:
            print("[MEMORY] Memory limit reached.")
            return False

        item = self._validate_memory({
            "id": str(uuid.uuid4()),
            "category": memory["category"],
            "key": memory["key"],
            "value": memory["value"],
            "source": memory.get("source", "user_explicit"),
            "importance": memory.get("importance", 3),
            "created_at": now,
            "updated_at": now,
        })
        self.memories.append(item)
        if save:
            self.save()
        print(f"[MEMORY] Saved: {item['key']} = {item['value']}")
        return True

    def remember(self, fact):
        fact = fact.strip().rstrip(".!?").strip()
        if not fact:
            return False
        if self.is_sensitive(fact):
            print("[MEMORY] Rejected sensitive information.")
            return False
        extracted = self.extract_from_text(fact, source="user_explicit")
        if extracted:
            return self._merge_or_add(extracted)
        return self._merge_or_add({
            "category": "general",
            "key": self._key_from_text(fact),
            "value": fact,
            "source": "manual",
            "importance": 3,
        })

    def extract_from_text(self, text, source="user_explicit"):
        text = text.strip()
        if not text or len(text) > 200:
            return None
        if text.endswith("?") or text.startswith(("what ", "which ", "who ", "where ", "when ", "how ")):
            return None
        if self.is_sensitive(text):
            print("[MEMORY] Rejected sensitive information.")
            return None

        lowered = text.lower()
        negative = re.search(r"\b(no longer|don't|do not|stopped|quit)\b", lowered)

        match = re.search(
            r"\b(?:my |the )?(?:favourite|favorite)\s+([a-z][a-z ]{0,30})\s+is\s+([^.!?]+)",
            text,
            re.IGNORECASE,
        )
        if match:
            subject = re.sub(r"\s+", "_", match.group(1).strip().lower())
            return {
                "category": "preferences",
                "key": f"favourite_{subject}",
                "value": match.group(2).strip().rstrip("."),
                "source": source,
                "importance": 5,
            }

        match = re.search(r"\bmy goal is(?: to)?\s+([^.!?]+)", text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            return {
                "category": "goals",
                "key": "primary_goals_list",
                "value": value,
                "source": source,
                "importance": 5,
            }

        match = re.search(
            r"\b(?:i am|i'm|i have)\s+(?:(?:currently|started)\s+)?learning\s+([^.!?]+)",
            text,
            re.IGNORECASE,
        )
        if match:
            value = match.group(1).strip()
            value = re.sub(r"\btoo$", "", value, flags=re.IGNORECASE).strip()
            return {
                "category": "education",
                "key": "learning_interests_list",
                "value": value,
                "source": source,
                "importance": 4,
            }

        match = re.search(r"\b(?:i am|i'm|i)?\s*(?:study|studying|studies)\s+([^.!?]+)", text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            return {
                "category": "education",
                "key": "education_list",
                "value": value,
                "source": source,
                "importance": 4,
            }

        match = re.search(r"\b(?:i am|i'm)\s+(?:currently\s+)?working on\s+([^.!?]+)", text, re.IGNORECASE)
        if not match:
            match = re.search(r"\b(?:i am|i'm)\s+building\s+([^.!?]+)", text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            return {
                "category": "projects",
                "key": "active_projects_list",
                "value": value,
                "source": source,
                "importance": 5,
            }

        match = re.search(r"\bmy hobby is\s+([^.!?]+)", text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            return {
                "category": "interests",
                "key": "hobbies_list",
                "value": value,
                "source": source,
                "importance": 3,
            }

        match = re.search(r"\bi (?:prefer|use)\s+([^.!?]+)", text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            if "use" in match.group(0).lower():
                key = "tools_used_list"
            else:
                key = f"preferred_{self._key_from_text(value)}"
            return {
                "category": "preferences",
                "key": key,
                "value": value,
                "source": source,
                "importance": 4,
            }

        match = re.search(r"\b(?:i\s+)?(?:no longer use|don't use|do not use|stopped using)\s+([^.!?]+)", text, re.IGNORECASE)
        if match:
            value = match.group(1).strip()
            existing = self._find_by_key("preferences", "tools_used_list")
            if existing:
                remaining = [
                    item for item in re.split(r"\s*(?:,| and |&)\s*", existing["value"])
                    if item.lower() != value.lower()
                ]
                if remaining:
                    existing["value"] = ", ".join(remaining)
                    existing["updated_at"] = self._now()
                    self.save()
                else:
                    self.memories.remove(existing)
                    self.save()
                print(f"[MEMORY] Deleted preference for: {value}")
            return None

        match = re.search(r"\bi use\s+([^.!?]+)", text, re.IGNORECASE)
        if match:
            return {
                "category": "preferences",
                "key": "tools_used_list",
                "value": match.group(1).strip(),
                "source": source,
                "importance": 4,
            }

        return None

    def extract_and_save(self, text):
        extracted = self.extract_from_text(text)
        if extracted:
            return self._merge_or_add(extracted)
        return False

    def search(self, query, limit=10):
        query = query.lower().strip()
        if not query:
            return list(self.memories[:limit])
        terms = [term for term in re.findall(r"[a-z0-9]+", query) if len(term) > 1]
        ranked = []
        for item in self.memories:
            haystack = " ".join([
                item["category"],
                item["key"].replace("_", " "),
                item["value"],
            ]).lower()
            score = sum(3 for term in terms if term in haystack)
            score += item["importance"]
            if score > item["importance"]:
                ranked.append((score, item))
        ranked.sort(key=lambda entry: (entry[0], entry[1]["updated_at"]), reverse=True)
        return [item for _, item in ranked[:limit]]

    def relevant(self, text, limit=8):
        if "what " in text.lower() or "what is" in text.lower():
            terms = re.findall(r"[a-z0-9]+", text.lower())
            category_terms = {
                "colour": "preferences",
                "color": "preferences",
                "learning": "education",
                "learn": "education",
                "project": "projects",
                "goal": "goals",
                "hobby": "interests",
                "prefer": "preferences",
            }
            categories = {
                category_terms[term]
                for term in terms
                if term in category_terms
            }
            if categories:
                matches = [item for item in self.memories if item["category"] in categories]
                matches.sort(key=lambda item: item["importance"], reverse=True)
                return matches[:limit]
        return self.search(text, limit=limit)

    def list_category(self, category):
        category = category.lower()
        if not category:
            return list(self.memories)
        return [item for item in self.memories if item["category"] == category]

    def forget_matches(self, target):
        target = target.lower().strip()
        if not target:
            return 0
        matches = [
            item for item in self.memories
            if target in " ".join([
                item["category"],
                item["key"].replace("_", " "),
                item["value"],
            ]).lower()
        ]
        for item in matches:
            self.memories.remove(item)
            print(f"[MEMORY] Deleted: {item['key']} = {item['value']}")
        if matches:
            self.save()
        return len(matches)

    def clear(self):
        count = len(self.memories)
        self.memories.clear()
        self.save()
        print(f"[MEMORY] Cleared {count} memories.")
        return count

    def export(self, export_file=None):
        if export_file is None:
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            export_file = self.memory_file.with_name(f"memory_export.{timestamp}.json")
        else:
            export_file = Path(export_file)
        payload = {"version": 2, "memories": self.memories}
        export_file.parent.mkdir(parents=True, exist_ok=True)
        export_file.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"[MEMORY] Exported to {export_file.name}")
        return export_file

    def stats(self):
        category_counts = {category: 0 for category in sorted(CATEGORIES)}
        last_updated = None
        for item in self.memories:
            category_counts[item["category"]] += 1
            if last_updated is None or item["updated_at"] > last_updated:
                last_updated = item["updated_at"]
        return {
            "total": len(self.memories),
            "categories": category_counts,
            "last_updated": last_updated,
        }
