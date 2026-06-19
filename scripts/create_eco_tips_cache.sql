CREATE TABLE eco_tips_cache (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    top_source VARCHAR(50) NOT NULL,
    tips_json TEXT NOT NULL,
    generated_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
