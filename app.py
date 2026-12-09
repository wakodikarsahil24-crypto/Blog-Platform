
import os
import secrets
from datetime import datetime, timezone

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, jsonify, abort
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user,
    logout_user, login_required, current_user
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import (
    generate_password_hash, check_password_hash
)
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

app.config["SECRET_KEY"] = os.getenv(
    "SECRET_KEY", secrets.token_hex(32)
)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL", "sqlite:///blog.db"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
csrf = CSRFProtect(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"


# DATABASE MODELS

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(
        db.String(100), unique=True, nullable=False
    )
    email = db.Column(
        db.String(150), unique=True, nullable=False
    )
    password = db.Column(db.String(255), nullable=False)


class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False
    )

    author = db.relationship("User", backref="posts")


class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("user.id"), nullable=False
    )
    post_id = db.Column(
        db.Integer, db.ForeignKey("post.id"), nullable=False
    )

    author = db.relationship("User", backref="comments")
    post = db.relationship(
        "Post",
        backref=db.backref(
            "comments", cascade="all, delete-orphan"
        )
    )


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# HOME PAGE

@app.route("/")
def home():
    posts = Post.query.order_by(
        Post.created_at.desc()
    ).all()

    return render_template("index.html", posts=posts)


# REGISTER

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not username or not email or len(password) < 8:
            flash("Enter valid details and at least 8 password characters.", "danger")
            return redirect(url_for("register"))

        if len(username) > 100 or len(email) > 150 or "@" not in email:
            flash("Invalid username or email.", "danger")
            return redirect(url_for("register"))

        existing_user = User.query.filter(
            (User.email == email) |
            (User.username == username)
        ).first()

        if existing_user:
            flash("Username or email already exists.", "danger")
            return redirect(url_for("register"))

        user = User(
            username=username,
            email=email,
            password=generate_password_hash(password)
        )

        db.session.add(user)
        db.session.commit()

        flash("Registration successful!", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


# LOGIN

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            login_user(user)
            flash("Login successful!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "danger")

    return render_template("login.html")


# LOGOUT

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Logged out successfully.", "success")
    return redirect(url_for("home"))


# DASHBOARD

@app.route("/dashboard")
@login_required
def dashboard():
    posts = Post.query.filter_by(
        user_id=current_user.id
    ).order_by(Post.created_at.desc()).all()

    return render_template("dashboard.html", posts=posts)


# CREATE POST

@app.route("/create", methods=["GET", "POST"])
@login_required
def create_post():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()

        if not title or not content or len(title) > 200:
            flash("Enter a valid title and content.", "danger")
            return redirect(url_for("create_post"))

        post = Post(
            title=title,
            content=content,
            user_id=current_user.id
        )

        db.session.add(post)
        db.session.commit()

        flash("Post created successfully!", "success")
        return redirect(url_for("dashboard"))

    return render_template("create_post.html")


# VIEW POST

@app.route("/post/<int:post_id>")
def view_post(post_id):
    post = db.get_or_404(Post, post_id)

    return render_template("post.html", post=post)


# EDIT POST

@app.route("/edit/<int:post_id>", methods=["GET", "POST"])
@login_required
def edit_post(post_id):
    post = db.get_or_404(Post, post_id)

    if post.user_id != current_user.id:
        abort(403)

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()

        if not title or not content or len(title) > 200:
            flash("Enter a valid title and content.", "danger")
            return redirect(url_for("edit_post", post_id=post.id))

        post.title = title
        post.content = content

        db.session.commit()

        flash("Post updated successfully!", "success")
        return redirect(url_for("dashboard"))

    return render_template("edit_post.html", post=post)


# DELETE POST

@app.route("/delete/<int:post_id>", methods=["POST"])
@login_required
def delete_post(post_id):
    post = db.get_or_404(Post, post_id)

    if post.user_id != current_user.id:
        abort(403)

    db.session.delete(post)
    db.session.commit()

    flash("Post deleted successfully!", "success")
    return redirect(url_for("dashboard"))


# ADD COMMENT

@app.route("/comment/<int:post_id>", methods=["POST"])
@login_required
def add_comment(post_id):
    post = db.get_or_404(Post, post_id)
    content = request.form.get("content", "").strip()

    if not content:
        flash("Comment cannot be empty.", "danger")
        return redirect(url_for("view_post", post_id=post.id))

    comment = Comment(
        content=content,
        user_id=current_user.id,
        post_id=post.id
    )

    db.session.add(comment)
    db.session.commit()

    flash("Comment added successfully!", "success")
    return redirect(url_for("view_post", post_id=post.id))


# DELETE COMMENT

@app.route("/comment/delete/<int:comment_id>", methods=["POST"])
@login_required
def delete_comment(comment_id):
    comment = db.get_or_404(Comment, comment_id)

    if comment.user_id != current_user.id:
        abort(403)

    post_id = comment.post_id

    db.session.delete(comment)
    db.session.commit()

    flash("Comment deleted successfully!", "success")
    return redirect(url_for("view_post", post_id=post_id))


# REST API - GET ALL POSTS

@app.route("/api/posts", methods=["GET"])
def api_posts():
    posts = Post.query.order_by(Post.created_at.desc()).all()

    return jsonify([
        {
            "id": post.id,
            "title": post.title,
            "content": post.content,
            "author": post.author.username,
            "created_at": post.created_at.isoformat()
        }
        for post in posts
    ])


# REST API - GET SINGLE POST

@app.route("/api/posts/<int:post_id>", methods=["GET"])
def api_single_post(post_id):
    post = db.session.get(Post, post_id)

    if not post:
        return jsonify({"error": "Post not found"}), 404

    return jsonify({
        "id": post.id,
        "title": post.title,
        "content": post.content,
        "author": post.author.username,
        "created_at": post.created_at.isoformat(),
        "comments": [
            {
                "id": comment.id,
                "content": comment.content,
                "author": comment.author.username
            }
            for comment in post.comments
        ]
    })


@app.route("/api/health")
def health():
    return jsonify({"status": "success"})


# DATABASE INITIALIZATION

with app.app_context():
    db.create_all()


if __name__ == "__main__":
    app.run(debug=True)
