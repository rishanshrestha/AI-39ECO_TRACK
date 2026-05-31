
import json
import os
from flask import Blueprint, Response, flash, redirect, render_template, request, url_for, current_app, session
from werkzeug.utils import secure_filename
from app.models import user
from flask_login import current_user
from app.utils.db import get_db_connection

account_bp = Blueprint("account", __name__)


#---------------- SETTINGS ----------------
@account_bp.route("/settings", methods=["GET", "POST"])
def settings():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # USER PREFERENCES
    cursor.execute("""
        SELECT *
        FROM user_preferences
        WHERE user_id = %s
    """, (session.get("current_user.id"),))

    prefs = cursor.fetchone()

    if not prefs:

        prefs = {
            "default_view": "personal",
            "co2_unit": "kg",
            "date_format": "DD/MM/YYYY",
            "is_public": 0
        }

    # NOTIFICATION DATA
    notif = {
        "weekly_summary": 1,
        "alert_notifications": 1,
        "goal_notifications": 1
    }

    cursor.close()
    connection.close()

    return render_template(
        "settings.html",
        prefs=prefs,
        notif=notif, username=session.get("username")
    )
    
    
    
#---------------- WHAT'S NEW ----------------  
    
@account_bp.route("/whats-new")
def whats_new():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get updates
    cursor.execute("""
        SELECT *
        FROM whats_new
        ORDER BY id DESC
    """)

    updates = cursor.fetchall()

    entries = []

    # Get changes for each update
    for update in updates:

        cursor.execute("""
            SELECT change_text
            FROM whats_new_changes
            WHERE update_id = %s
        """, (update["id"],))

        changes_data = cursor.fetchall()

        changes = [c["change_text"] for c in changes_data]

        entries.append({
            "title": update["title"],
            "badge": update["badge"],
            "version": update["version"],
            "date": update["release_date"],
            "is_new": update["is_new"],
            "changes": changes
        })

    cursor.close()
    connection.close()

    return render_template(
        "whats_new.html",
        entries=entries,username=session.get("username")
    )



#---------------- HELP & SUPPORT ----------------

@account_bp.route("/help")
def help():
    return render_template("help.html", username=session.get('username', 'Guest User'))

@account_bp.route("/help/contact", methods=["POST"])
def help_contact():

    subject = request.form.get("subject")
    message = request.form.get("message")

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            """
            INSERT INTO support_messages
            (user_id, subject, message)
            VALUES (%s, %s, %s)
            """,
            (
                current_user.id,
                subject,
                message
            )
        )

        connection.commit()

        flash("Support message sent successfully!", "success")

    except Exception as e:

        connection.rollback()

        flash(f"Error: {str(e)}", "danger")

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for("account.help"))



#---------------- SETTINGS UPDATE ----------------
@account_bp.route("/settings/update", methods=["POST"])
def settings_update():
    print("FORM DATA:", request.form)
    print("SECTION:", request.form.get("section"))


    section = request.form.get("section")

    # ✅ FIX: correct session key (CHANGE IF YOUR PROJECT USES DIFFERENT NAME)
    user_id = session.get("user_id")

    if not user_id:
        flash("Session expired. Please login again.", "danger")
        return redirect(url_for("auth.login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        # ==================================
        # ACCOUNT UPDATE
        # ==================================
        if section == "account":

            display_name = request.form.get("display_name")
            username = request.form.get("username")

            profile_image = request.files.get("profile_image")
            image_filename = None

            # --------------------------
            # Upload image safely
            # --------------------------
            if profile_image and profile_image.filename:

                filename = secure_filename(profile_image.filename)

                upload_folder = os.path.join(
                    current_app.root_path,
                    "static/uploads/profile"
                )

                os.makedirs(upload_folder, exist_ok=True)

                file_path = os.path.join(upload_folder, filename)
                profile_image.save(file_path)

                image_filename = filename

            # --------------------------
            # Build safe dynamic query
            # --------------------------
            fields = []
            values = []

            if display_name:
                fields.append("display_name=%s")
                values.append(display_name)

            if username:
                fields.append("username=%s")
                values.append(username)

            if image_filename:
                fields.append("profile_image=%s")
                values.append(image_filename)

            # ❗ IMPORTANT: prevent empty SQL crash
            if not fields:
                flash("No changes detected", "warning")
                return redirect(url_for("account.settings"))

            query = f"""
                UPDATE users
                SET {", ".join(fields)}
                WHERE id=%s
            """

            values.append(user_id)

            print("DEBUG QUERY:", query)
            print("DEBUG VALUES:", values)

            cursor.execute(query, values)
            connection.commit()

            flash("Profile updated successfully", "success")

        # ==================================
        # PREFERENCES UPDATE
        # ==================================
        elif section == "preferences":

            co2_unit = request.form.get("co2_unit")
            date_format = request.form.get("date_format")

            cursor.execute("""
                SELECT id
                FROM user_preferences
                WHERE user_id = %s
            """, (user_id,))

            existing = cursor.fetchone()

            if existing:

                cursor.execute("""
                    UPDATE user_preferences
                    SET co2_unit = %s,
                        date_format = %s
                    WHERE user_id = %s
                """, (
                    co2_unit,
                    date_format,
                    user_id
                ))

            else:

                cursor.execute("""
                    INSERT INTO user_preferences
                    (user_id, co2_unit, date_format)
                    VALUES (%s, %s, %s)
                """, (
                    user_id,
                    co2_unit,
                    date_format
                ))

            connection.commit()

            flash("Preferences updated successfully", "success")

        else:
            flash("Invalid section", "danger")

    except Exception as e:

        connection.rollback()

        # 🔥 IMPORTANT: show real error (not fake message)
        print("FULL ERROR:", str(e))
        flash(str(e), "danger")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("account.settings"))


#---------------- ACCOUNT DELETION ----------------

@account_bp.route("/delete-account", methods=["POST"])
def delete_account():

    confirm = request.form.get("confirm_delete")

    if confirm != "DELETE":
        flash("Please type DELETE correctly.", "danger")
        return redirect(url_for("account.settings"))

    # Delete account logic here

    flash("Account deleted successfully.", "success")

    return redirect(url_for("account.settings"))



#---------------- CLEAR ACTIVITY DATA ----------------

@account_bp.route("/clear-activity-data", methods=["POST", "GET"])
def clear_activity_data():

    connection = get_db_connection()
    cursor = connection.cursor()

    try:

        cursor.execute(
            "DELETE FROM chat_history WHERE user_id = %s",
            (session.get("current_user.id"),)
        )

        connection.commit()

        flash("Activity cleared.", "success")

    except Exception as e:

        connection.rollback()

        flash(str(e), "danger")

    finally:

        cursor.close()
        connection.close()

    return redirect(url_for("account.settings"))
        
        
 #---------------- DOWNLOAD DATA ----------------
        
@account_bp.route("/download-data")
def download_data():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        # Get user info
        cursor.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = %s",
            (session.get("current_user.id"),)
        )

        user_data = cursor.fetchone()

        # Get chat history
        cursor.execute(
            "SELECT * FROM chat_history WHERE user_id = %s",
            (session.get("current_user.id"),)
        )

        chats = cursor.fetchall()

        # Get preferences
        cursor.execute(
            "SELECT * FROM user_preferences WHERE user_id = %s",
            (session.get("current_user.id"),)
        )

        prefs = cursor.fetchone()

        export_data = {
            "user": user_data,
            "preferences": prefs,
            "chat_history": chats
        }

        json_data = json.dumps(
            export_data,
            default=str,
            indent=4
        )

        return Response(
            json_data,
            mimetype="application/json",
            headers={
                "Content-Disposition":
                "attachment;filename=ecotrack_data.json"
            }
        )

    finally:

        cursor.close()
        connection.close()        