use serde::Serialize;
use sha2::{Digest, Sha256};
use std::collections::HashSet;
use std::env;
use std::fs::{self, File};
use std::io::{self, Read};
use std::path::{Path, PathBuf};
use zip::ZipArchive;

#[derive(Serialize)]
struct ImageEntry {
    index: usize,
    original_name: String,
    extension: String,
    extracted_path: String,
    size_bytes: u64,
    sha256: String,
    is_duplicate_of: Option<String>,
}

#[derive(Serialize)]
struct InspectReport {
    input_zip: String,
    output_root: String,
    total_zip_entries: usize,
    total_images: usize,
    unique_images: usize,
    duplicate_images: usize,
    skipped_non_images: usize,
    errors: Vec<String>,
    images: Vec<ImageEntry>,
}

fn is_supported_image(path: &Path) -> bool {
    match path.extension().and_then(|e| e.to_str()) {
        Some(ext) => matches!(
            ext.to_ascii_lowercase().as_str(),
            "jpg" | "jpeg" | "png" | "webp" | "bmp" | "tif" | "tiff"
        ),
        None => false,
    }
}

fn compute_sha256(path: &Path) -> io::Result<String> {
    let mut file = File::open(path)?;
    let mut hasher = Sha256::new();
    let mut buffer = [0u8; 8192];
    loop {
        let n = file.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        hasher.update(&buffer[..n]);
    }
    Ok(hex::encode(hasher.finalize()))
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 3 {
        eprintln!("Usage: thesis_renamer_engine <input.zip> <output_dir>");
        std::process::exit(1);
    }

    let zip_path = PathBuf::from(&args[1]);
    let base_output = PathBuf::from(&args[2]);

    if !zip_path.exists() {
        eprintln!("Error: Input ZIP not found: {}", zip_path.display());
        std::process::exit(1);
    }

    // Create organized output directories
    let output_root = base_output.join("Thesis_Book_Renamer_Output");
    let extract_dir = output_root.join(".state").join("extracted");
    let dirs_to_create = [
        output_root.join("RENAMED_THESIS_BOOKS"),
        output_root.join("NEEDS_REVIEW"),
        output_root.join("PROCESSING_REPORT"),
        output_root.join("ERRORS"),
        extract_dir.clone(),
    ];

    for dir in &dirs_to_create {
        if let Err(e) = fs::create_dir_all(dir) {
            eprintln!("Error creating directory {}: {}", dir.display(), e);
            std::process::exit(1);
        }
    }

    let file = match File::open(&zip_path) {
        Ok(f) => f,
        Err(e) => {
            eprintln!("Error opening ZIP: {}", e);
            std::process::exit(1);
        }
    };

    let mut archive = match ZipArchive::new(file) {
        Ok(a) => a,
        Err(e) => {
            eprintln!("Error reading ZIP archive: {}", e);
            std::process::exit(1);
        }
    };

    let total_zip_entries = archive.len();
    let mut seen_hashes = HashSet::new();
    let mut images = Vec::new();
    let mut errors = Vec::new();
    let mut skipped_non_images = 0usize;
    let mut duplicate_images = 0usize;
    let mut image_index = 0usize;

    for i in 0..total_zip_entries {
        let mut entry = match archive.by_index(i) {
            Ok(e) => e,
            Err(e) => {
                errors.push(format!("ZIP entry {} error: {}", i, e));
                continue;
            }
        };

        if entry.is_dir() {
            continue;
        }

        let enclosed = match entry.enclosed_name() {
            Some(p) => p.to_path_buf(),
            None => {
                errors.push(format!("Skipped unsafe path in ZIP entry {}", i));
                continue;
            }
        };

        // Ignore macOS metadata files
        let path_str = enclosed.to_string_lossy();
        if path_str.contains("__MACOSX") {
            skipped_non_images += 1;
            continue;
        }

        if !is_supported_image(&enclosed) {
            skipped_non_images += 1;
            continue;
        }

        let original_name = enclosed
            .file_name()
            .unwrap_or_default()
            .to_string_lossy()
            .to_string();
        let extension = enclosed
            .extension()
            .unwrap_or_default()
            .to_string_lossy()
            .to_string();

        image_index += 1;
        let safe_extract_name = format!("{:06}_{}", image_index, original_name);
        let target_path = extract_dir.join(&safe_extract_name);

        let mut out_file = match File::create(&target_path) {
            Ok(f) => f,
            Err(e) => {
                errors.push(format!("Failed to create {}: {}", original_name, e));
                continue;
            }
        };

        if let Err(e) = io::copy(&mut entry, &mut out_file) {
            errors.push(format!("Failed to extract {}: {}", original_name, e));
            continue;
        }

        let size_bytes = entry.size();
        let sha256 = match compute_sha256(&target_path) {
            Ok(h) => h,
            Err(e) => {
                errors.push(format!("Failed to hash {}: {}", original_name, e));
                continue;
            }
        };

        let is_duplicate_of = if seen_hashes.contains(&sha256) {
            duplicate_images += 1;
            images
                .iter()
                .find(|img: &&ImageEntry| img.sha256 == sha256)
                .map(|img| img.original_name.clone())
        } else {
            seen_hashes.insert(sha256.clone());
            None
        };

        images.push(ImageEntry {
            index: image_index,
            original_name,
            extension,
            extracted_path: target_path.to_string_lossy().to_string(),
            size_bytes,
            sha256,
            is_duplicate_of,
        });
    }

    let report = InspectReport {
        input_zip: zip_path.to_string_lossy().to_string(),
        output_root: output_root.to_string_lossy().to_string(),
        total_zip_entries,
        total_images: images.len(),
        unique_images: images.len() - duplicate_images,
        duplicate_images,
        skipped_non_images,
        errors,
        images,
    };

    match serde_json::to_string_pretty(&report) {
        Ok(json) => {
            let manifest_path = output_root.join(".state").join("manifest.json");
            if let Err(e) = fs::write(&manifest_path, &json) {
                eprintln!("Warning: could not write manifest.json: {}", e);
            }
            println!("{}", json);
        }
        Err(e) => {
            eprintln!("Error serializing JSON: {}", e);
            std::process::exit(1);
        }
    }
}
