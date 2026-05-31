from app import create_app
from app.utils.db import get_db_connection

app = create_app()

with app.app_context():

    db = get_db_connection()
    cursor = db.cursor()

    # # Create users table
    # cursor.execute("""
    #     CREATE TABLE IF NOT EXISTS users (
    #         id INT AUTO_INCREMENT PRIMARY KEY,
    #         username VARCHAR(255) NOT NULL UNIQUE,
    #         email VARCHAR(255) NOT NULL UNIQUE,
    #         password VARCHAR(255) NOT NULL,
    #         role ENUM('user', 'admin') DEFAULT 'user',
    #         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    #         google_account BOOLEAN DEFAULT FALSE
    #     )
    # """)
    
    # #create rest passwords table
    # cursor.execute("""
    #     CREATE TABLE IF NOT EXISTS passwords (
    #         id INT AUTO_INCREMENT PRIMARY KEY,
    #         user_id INT NOT NULL,
    #         service VARCHAR(255) NOT NULL,
    #         password VARCHAR(255) NOT NULL,
    #         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    #         FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    #     )
    # """)
    # # Create user_preferences table
    # cursor.execute("""
    #     CREATE TABLE user_preferences (
    #       id INT AUTO_INCREMENT PRIMARY KEY,
    #       user_id INT NOT NULL,
    #       theme VARCHAR(50) DEFAULT 'light',
    #       language VARCHAR(50) DEFAULT 'English',
    #       notifications BOOLEAN DEFAULT TRUE,

    #       CONSTRAINT fk_pref_user
    #       FOREIGN KEY (user_id)
    #       REFERENCES users(id)
    #       ON DELETE CASCADE
    #    );
    # """)
    
    # # Create password_history table
    # cursor.execute("""
    #     CREATE TABLE IF NOT EXISTS password_history (
    #         id INT AUTO_INCREMENT PRIMARY KEY,
    #         user_id INT NOT NULL,
    #         old_password VARCHAR(255) NOT NULL,
    #         changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    #         FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
    #     )
    # """)
    
    # # Create chat_history table
    # cursor.execute("""
    #     CREATE TABLE IF NOT EXISTS chat_history (
    #       id INT AUTO_INCREMENT PRIMARY KEY,
    #        user_id INT,
    #        message TEXT,
    #        response TEXT,
    #        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    #        FOREIGN KEY (user_id)
    #        REFERENCES users(id)
    #        ON DELETE CASCADE
    #    );
    # """)
    
    # # Create support_messages table
    # cursor.execute("""
    #     CREATE TABLE IF NOT EXISTS support_messages (
    #         id INT AUTO_INCREMENT PRIMARY KEY,
    #         user_id INT,
    #         subject VARCHAR(255) NOT NULL,
    #         message TEXT NOT NULL,
    #         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    #         CONSTRAINT fk_support_user FOREIGN KEY (user_id)
    #         REFERENCES users(id)
    #         ON DELETE CASCADE
    #     )
    # """)
    
    # # create whats_new table
    # cursor.execute("""
    #     CREATE TABLE whats_new (
    #       id INT AUTO_INCREMENT PRIMARY KEY,
    #       title VARCHAR(255) NOT NULL,
    #       badge VARCHAR(100),
    #       version VARCHAR(50),
    #             release_date VARCHAR(100),
    #             is_new BOOLEAN DEFAULT TRUE,
    #             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    #     )
    # """)
    
    
    # # create whats_new_changes
    # cursor.execute("""
    #     CREATE TABLE whats_new_changes (
    #        id INT AUTO_INCREMENT PRIMARY KEY,
    #        update_id INT NOT NULL,
    #        change_text TEXT NOT NULL,

    #        FOREIGN KEY (update_id)
    #        REFERENCES whats_new(id)
    #        ON DELETE CASCADE
    #   );
    # """)
    
    
    # Create transport_footprint table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transport_footprints(
            id             INT AUTO_INCREMENT PRIMARY KEY,
            from_location  VARCHAR(500)  NOT NULL,
            to_location    VARCHAR(500)  NOT NULL,
            transport_mode VARCHAR(20)   NOT NULL,
            distance_km    DECIMAL(10,2) NOT NULL,
            passengers     INT           NOT NULL DEFAULT 1,
            co2_kg         DECIMAL(10,3) NOT NULL,
            created_at     DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cursor.close()
    db.close()

    print("Tables created successfully!")