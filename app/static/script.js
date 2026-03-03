// Global prefix for API endpoints (may be set by server-rendered templates)
const PREFIX = window.API_PREFIX || "";

document.addEventListener("DOMContentLoaded", () => {
    // ===== NAVIGATION BUTTONS (HOME PAGE) =====
    const btnDocs = document.getElementById("btn-documents");
    const btnBooks = document.getElementById("btn-books");
    const btnSmart = document.getElementById("btn-smart");

    if (btnDocs) {
        btnDocs.addEventListener("click", () => {
            window.location.href = PREFIX + "/process/upload?type=documents";
        });
    }
    if (btnBooks) {
        btnBooks.addEventListener("click", () => {
            window.location.href = PREFIX + "/process/upload?type=books";
        });
    }
    if (btnSmart) {
        btnSmart.addEventListener("click", () => {
            window.location.href = PREFIX + "/process/upload?type=smart";
        });
    }

    // ===== MODERN FILE UPLOAD HANDLER =====
    initializeUploadComponent();

    // ===== PROGRESS POLLING (EXISTING) =====
    if (window.location.pathname === (PREFIX + "/process/progress")) {
        initializeProgressPage();
    }
});

/**
 * Initialize the modern drag-and-drop upload component
 */
function initializeUploadComponent() {
    const dropZone = document.getElementById("dropZone");
    const fileInput = document.getElementById("fileInput");
    const fileList = document.getElementById("fileList");
    const uploadBtn = document.getElementById("uploadBtn");
    const clearBtn = document.getElementById("clearBtn");
    const uploadForm = document.getElementById("upload-form");
    const uploadStatus = document.getElementById("uploadStatus");

    // Exit if we're not on the upload page
    if (!dropZone || !fileInput) return;

    // File storage array
    let selectedFiles = [];

    // ===== DRAG & DROP HANDLERS =====
    dropZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.add("dragover");
    });

    dropZone.addEventListener("dragleave", (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove("dragover");
    });

    dropZone.addEventListener("drop", (e) => {
        e.preventDefault();
        e.stopPropagation();
        dropZone.classList.remove("dragover");
        
        // Collect files from drag & drop
        const droppedFiles = Array.from(e.dataTransfer.files);
        addFiles(droppedFiles);
    });

    // ===== CLICK TO BROWSE =====
    dropZone.addEventListener("click", () => {
        fileInput.click();
    });

    // ===== FILE INPUT CHANGE HANDLER =====
    fileInput.addEventListener("change", () => {
        const newFiles = Array.from(fileInput.files);
        addFiles(newFiles);
        // Reset input so same file can be selected again
        fileInput.value = "";
    });

    /**
     * Add files to selectedFiles array and render UI
     * @param {File[]} files - Array of File objects
     */
    function addFiles(files) {
        files.forEach(file => {
            // Check if file already exists
            if (!selectedFiles.some(f => f.name === file.name && f.size === file.size)) {
                selectedFiles.push(file);
            }
        });
        renderFileList();
        updateUploadButton();
    }

    /**
     * Remove a file from the selectedFiles array
     * @param {number} index - Index in selectedFiles array
     */
    function removeFile(index) {
        selectedFiles.splice(index, 1);
        renderFileList();
        updateUploadButton();
    }

    /**
     * Render the file preview list
     */
    function renderFileList() {
        fileList.innerHTML = "";
        
        if (selectedFiles.length === 0) {
            clearBtn.style.display = "none";
            return;
        }

        clearBtn.style.display = "block";

        selectedFiles.forEach((file, index) => {
            const fileCard = createFileCard(file, index);
            fileList.appendChild(fileCard);
        });
    }

    /**
     * Create a file card element
     * @param {File} file - File object
     * @param {number} index - Index in array
     * @returns {HTMLElement} File card element
     */
    function createFileCard(file, index) {
        const card = document.createElement("div");
        card.className = "file-card";
        card.dataset.fileIndex = index;

        const fileIcon = getFileIcon(file.type);
        const fileSize = formatFileSize(file.size);

        card.innerHTML = `
            <div class="file-icon">${fileIcon}</div>
            <div class="file-info">
                <div class="file-name">${file.name}</div>
                <div class="file-details">
                    <span class="file-size">${fileSize}</span>
                    <span class="status-badge waiting">Waiting</span>
                </div>
                <div class="progress-bar">
                    <div class="progress-bar-fill"></div>
                </div>
                <div class="progress-text">0%</div>
            </div>
            <button class="remove-btn" type="button">×</button>
        `;

        // Remove button handler
        card.querySelector(".remove-btn").addEventListener("click", (e) => {
            e.preventDefault();
            e.stopPropagation();
            removeFile(index);
        });

        return card;
    }

    /**
     * Get file icon based on file type
     * @param {string} mimeType - MIME type of file
     * @returns {string} Emoji icon
     */
    function getFileIcon(mimeType) {
        if (mimeType.includes("pdf")) return "📕";
        if (mimeType.includes("word") || mimeType.includes("document")) return "📄";
        if (mimeType.includes("excel") || mimeType.includes("spreadsheet")) return "📊";
        if (mimeType.includes("text") || mimeType.includes("csv")) return "📝";
        return "📄";
    }

    /**
     * Format file size to human readable
     * @param {number} bytes - File size in bytes
     * @returns {string} Formatted size string
     */
    function formatFileSize(bytes) {
        if (bytes === 0) return "0 Bytes";
        const k = 1024;
        const sizes = ["Bytes", "KB", "MB", "GB"];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return Math.round((bytes / Math.pow(k, i)) * 100) / 100 + " " + sizes[i];
    }

    /**
     * Update upload button state
     */
    function updateUploadButton() {
        uploadBtn.disabled = selectedFiles.length === 0;
    }

    /**
     * Update file card progress and status
     * @param {number} index - File index
     * @param {number} percent - Progress percentage (0-100)
     * @param {string} status - Status badge text
     */
    function updateFileProgress(index, percent, status) {
        const card = fileList.querySelector(`[data-file-index="${index}"]`);
        if (card) {
            const fill = card.querySelector(".progress-bar-fill");
            const text = card.querySelector(".progress-text");
            const badge = card.querySelector(".status-badge");

            fill.style.width = percent + "%";
            text.textContent = percent + "%";
            
            // Update badge class and text
            badge.textContent = status;
            badge.className = "status-badge";
            
            if (status === "Uploading...") {
                badge.classList.add("uploading");
            } else if (status === "Uploaded ✓") {
                badge.classList.add("done");
            } else if (status === "Error") {
                badge.classList.add("error");
            }
        }
    }

    /**
     * Handle file upload
     */
    async function uploadFiles() {
        if (selectedFiles.length === 0) return;

        uploadBtn.disabled = true;
        uploadStatus.style.display = "none";

        // Get doc_type from hidden form
        const docType = uploadForm.querySelector('input[name="doc_type"]').value;

        // Update all files to "Uploading..." status
        selectedFiles.forEach((file, index) => {
            updateFileProgress(index, 0, "Uploading...");
        });

        try {
            // Upload files sequentially
            for (let i = 0; i < selectedFiles.length; i++) {
                await uploadSingleFile(i, docType);
            }

            // Show success message
            showStatus("✓ All files uploaded successfully!", "success");
            
            // Redirect to progress page after 2 seconds
            setTimeout(() => {
                window.location.href = PREFIX + "/process/progress";
            }, 2000);

        } catch (error) {
            console.error("Upload error:", error);
            showStatus("✗ Upload failed: " + error.message, "error");
            uploadBtn.disabled = false;
        }
    }

    /**
     * Upload a single file and track progress
     * @param {number} index - File index
     * @param {string} docType - Document type
     * @returns {Promise<void>}
     */
    async function uploadSingleFile(index, docType) {
        return new Promise((resolve, reject) => {
            const file = selectedFiles[index];
            const formData = new FormData();
            formData.append("file", file);
            formData.append("doc_type", docType);

            const xhr = new XMLHttpRequest();

            // Track upload progress
            xhr.upload.addEventListener("progress", (e) => {
                if (e.lengthComputable) {
                    const percentComplete = Math.round((e.loaded / e.total) * 100);
                    updateFileProgress(index, percentComplete, "Uploading...");
                }
            });

            // Handle completion
            xhr.addEventListener("load", () => {
                if (xhr.status === 200) {
                    updateFileProgress(index, 100, "Uploaded ✓");
                    resolve();
                } else {
                    updateFileProgress(index, 0, "Error");
                    reject(new Error("Upload failed with status " + xhr.status));
                }
            });

            // Handle error
            xhr.addEventListener("error", () => {
                updateFileProgress(index, 0, "Error");
                reject(new Error("Network error during upload"));
            });

            // Start upload
            xhr.open("POST", PREFIX + "/process/upload", true);
            xhr.send(formData);
        });
    }

    /**
     * Show status message
     * @param {string} message - Status message
     * @param {string} type - Message type: "success", "error"
     */
    function showStatus(message, type) {
        uploadStatus.className = "upload-status " + type;
        uploadStatus.querySelector(".status-message").textContent = message;
        uploadStatus.style.display = "block";
    }

    // ===== UPLOAD BUTTON HANDLER =====
    uploadBtn.addEventListener("click", uploadFiles);

    // ===== CLEAR BUTTON HANDLER =====
    clearBtn.addEventListener("click", () => {
        selectedFiles = [];
        fileInput.value = "";
        renderFileList();
        updateUploadButton();
    });
}

/**
 * Initialize the progress polling page
 */
function initializeProgressPage() {
    const stateEl = document.getElementById("state");
    const stageEl = document.getElementById("stage");
    const lastRunEl = document.getElementById("last-run");
    const cards = {
        processed: document.getElementById("stat-processed"),
        review: document.getElementById("stat-review"),
        duplicates: document.getElementById("stat-duplicates"),
        failed: document.getElementById("stat-failed"),
        total: document.getElementById("stat-total"),
    };
    const bar = document.getElementById("progress-bar");
    const log = document.getElementById("activity-log");

    let pollingInterval = null;
    
    async function pollStatus() {
        try {
            const res = await fetch(PREFIX + "/status");
            const data = await res.json();
            stateEl.textContent = data.current_state;
            stageEl.textContent = data.current_stage || "-";
            lastRunEl.textContent = data.last_run || "-";
            Object.keys(cards).forEach((k) => {
                cards[k].textContent = data.stats[k] || 0;
            });
            const total = data.stats.total || 0;
            const done = data.stats.processed + data.stats.review + data.stats.duplicates + data.stats.failed;
            const percent = total ? Math.floor((done / total) * 100) : 0;
            bar.style.width = percent + "%";
            const entry = `[${new Date().toLocaleTimeString()}] state=${data.current_state} stage=${data.current_stage}`;
            log.textContent += entry + "\n";
            log.scrollTop = log.scrollHeight;
            
            // CRITICAL FIX: Stop polling when processing completes or errors
            // This prevents infinite loops and console spam after completion
            if (data.current_state === "completed" || data.current_state === "error") {
                clearInterval(pollingInterval);
                console.log(`[POLLING] Stopped - State is ${data.current_state}`);
                
                // Add completion message to log
                if (data.current_state === "completed") {
                    const finalEntry = "\n✓ PROCESSING COMPLETED SUCCESSFULLY\n";
                    log.textContent += finalEntry;
                } else if (data.current_state === "error") {
                    const errorEntry = "\n✗ PROCESSING FAILED\nError: " + (data.error || "Unknown error") + "\n";
                    log.textContent += errorEntry;
                }
                log.scrollTop = log.scrollHeight;
            }
        } catch (e) {
            console.error("status poll error", e);
        }
    }

    // Start polling at 2-second intervals
    pollingInterval = setInterval(pollStatus, 2000);
    // Execute immediately on page load to show initial status
    pollStatus();
}