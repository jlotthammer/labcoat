use std::{collections::HashSet, path::Path};

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct RecentRepository {
    pub path: String,
    pub name: String,
    pub last_opened_unix_ms: u64,
}

#[derive(Debug, Clone, Serialize, PartialEq, Eq)]
pub struct RecentRepositoryView {
    pub path: String,
    pub name: String,
    pub last_opened_unix_ms: u64,
    pub available: bool,
}

impl From<RecentRepository> for RecentRepositoryView {
    fn from(value: RecentRepository) -> Self {
        let available = Path::new(&value.path).join("notes").is_dir();
        Self {
            path: value.path,
            name: value.name,
            last_opened_unix_ms: value.last_opened_unix_ms,
            available,
        }
    }
}

pub fn normalize_recents(
    mut entries: Vec<RecentRepository>,
    capacity: usize,
) -> Vec<RecentRepository> {
    entries.sort_by_key(|entry| std::cmp::Reverse(entry.last_opened_unix_ms));
    let mut seen = HashSet::new();
    entries.retain(|entry| seen.insert(entry.path.clone()));
    entries.truncate(capacity);
    entries
}

#[cfg(test)]
mod tests {
    use super::*;

    fn repo(path: &str, timestamp: u64) -> RecentRepository {
        RecentRepository {
            path: path.to_string(),
            name: Path::new(path)
                .file_name()
                .unwrap_or_default()
                .to_string_lossy()
                .into_owned(),
            last_opened_unix_ms: timestamp,
        }
    }

    #[test]
    fn normalize_recents_deduplicates_by_path_and_keeps_newest() {
        let values = vec![repo("/a", 10), repo("/b", 20), repo("/a", 30)];
        let normalized = normalize_recents(values, 10);
        assert_eq!(normalized.len(), 2);
        assert_eq!(normalized[0].path, "/a");
        assert_eq!(normalized[0].last_opened_unix_ms, 30);
        assert_eq!(normalized[1].path, "/b");
    }

    #[test]
    fn normalize_recents_limits_capacity_in_mru_order() {
        let values = vec![repo("/a", 1), repo("/b", 3), repo("/c", 2)];
        let normalized = normalize_recents(values, 2);
        assert_eq!(normalized.iter().map(|x| x.path.as_str()).collect::<Vec<_>>(), vec!["/b", "/c"]);
    }
}
