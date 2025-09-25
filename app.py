from typing import Any, Optional
from flask import Flask, redirect, render_template, request, url_for, session
from flask_login import LoginManager, UserMixin, login_required, login_user, logout_user, current_user
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Integer, String, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column, validates, relationship
from sqlalchemy.engine import row
from datetime import timedelta
from email_validator import ValidatedEmail, validate_email, EmailNotValidError
from re import match
from flask_bcrypt import check_password_hash, generate_password_hash
from random import randint
from enum import Enum
from json import dumps


# Tạo app
app: Flask = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///database.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = "supersecretkey"

# Tạo database và quản lý đăng nhập
db: SQLAlchemy = SQLAlchemy(app)
login_manager: LoginManager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

# Quản lý phiên
app.config["SESSION_COOKIE_SAMESITE"] = 'Lax'
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=1)


# Tạo model người dùng
class Users(UserMixin, db.Model):
    __tablename__: str = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    password: Mapped[str] = mapped_column(String(64), nullable=False)
    email: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


    # Hàm kiểm tra email
    @validates("email")
    def validate_email(self, id: int, email: str) -> str:
        try:
            v: ValidatedEmail = validate_email(email)
        except EmailNotValidError as e:
            raise ValueError("Invalid Email!") from e
        return v.email

    # Hàm kiểm tra mật khẩu đầu vào
    def validate_input_password(password: str) -> bool:
        # Nó phải thỏa mãn các điều kiện:
        # Dài ít nhất 12 kí tự
        # Có ít nhất 1 chữ cái hoa, 1 chữ cái thường
        # Có ít nhất 1 số
        # Có ít nhất 1 kí tự đặc biệt
        pattern: str = r"^(?=.{12,}$)(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).*$"
        return bool(match(pattern, password))


# Khai báo truy vấn mà sẽ sử dụng sau này
query_check_username: str = r"SELECT id FROM users where username=:username;"
query_check_email: str = r"SELECT id FROM users where email=:email;"
query_search_user: str = r"SELECT * FROM users WHERE username=:username;"


# Lớp enum về độ khó của trò chơi
class Difficulty(Enum):
    EASY: str = "easy"
    MEDIUM: str = "medium"
    HARD: str = "hard"

    @classmethod
    def from_string(cls, value: str) -> Optional['Difficulty']:
        if not value:
            return None
        
        value = value.lower().strip()
        for difficulty in cls:
            if difficulty.value == value:
                return difficulty
        return None


# Trạng thái của các ô
class Grid_status(Enum):
    NOT_REVEAL: int = 0
    REVEALED: int = 1
    FLAGED: int = 2


# Lớp stack cho việc tìm và cho thấy miền ô trống
class Stack:
    def __init__(self) -> None:
        self.__list: list[tuple[int, int]]  = []
        self.__top: int = -1

    # Phương thức thêm phần tử
    def push(self, grid_pos: tuple[int, int]) -> None:
        self.__list.append(grid_pos)
        self.__top += 1
    
    # Phương thức đẩy phần tử
    def pop(self) -> tuple[int, int] | None:
        if self.__top == -1:
            return None
        else:
            self.__top -= 1
            return self.__list.pop(-1)
  
    # Phương thức xem phần tử ở đầu
    def show_top(self) -> tuple[int, int] | None:
        if self.__top == -1:
            return None
        else:
            return self.__list[self.__top]
        
    # Phương thức kiểm tra stack có trống không?
    def is_empty(self) -> bool:
        return self.__top == -1


# Số lượng hàng hoặc cột của bảng và số lượng mìn
# theo độ khó
FIELD_PARA: dict[Difficulty, dict[str, int]] = {
    Difficulty.EASY: {"size": 9, "mines": 10},
    Difficulty.MEDIUM: {"size": 16, "mines": 40},
    Difficulty.HARD: {"size": 24, "mines": 99}
}


# Hướng di chuyển, cho việc xét giá trị của ô không phải bom
# và xác định các ô xung quanh ô trống
directions: list[tuple[int, int]] = \
    [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


# Hàm sinh ngẫu nhiên, hiện tại sử dụng hàm random cơ bản
def ran_int(n: int) -> int:
    return randint(0, n - 1)


# Midderware để kiểm tra người dùng đã đăng nhập chưa
@app.before_request
def check_login() -> str | None:
    # Nếu đăng nhập rồi thì cho qua
    if(current_user.is_authenticated):
       return None

    # Nếu chưa nhưng đang cố gắng đến trang đăng nhâp hoặc
    # đăng kí thì cho qua
    if(request.endpoint in {"login", "register", "static", None}):
        return None

    # Các trường hợp còn lại thì đều chuyển về trang 
    # đăng nhập
    return redirect(url_for("login"))


# Trước khi thêm chức năng xác thực, ta cần tạo 1 hàm
# để flask_login có thể lấy người dùng thông qua id
@login_manager.user_loader
def load_user(user_id: Any) -> None:
    return db.session.get(Users, int(user_id))


# Hàm xử lý yêu cầu đăng kí 
@app.route("/register", methods=["GET", "POST"])
def register() -> str:
    if(request.method == "POST"):
        try:
            # Lấy các thông tin cần thiết
            username: str = request.form.get("username")
            email: str = request.form.get("email")
            password: str = request.form.get("password")

            # Sử dụng truy vấn để tìm tên người dùng trùng
            # Nếu tìm thấy thì ép đăng nhập lại
            if(db.session.execute(text(query_check_username).params(username=username)).first()):
                return render_template("register.html", error="Username already taken!")

            # Tương tự với trường hợp tìm thấy email trùng
            if(db.session.execute(text(query_check_email).params(email=email)).first()):
                return render_template("register.html", error="Email already taken!")

            # Trường hợp người dùng có thông qua proxy để chỉnh sửa yêu cầu
            if(not Users.validate_input_password(password)):
                raise ValueError("Invalid Password!")

            # Nếu không thấy cái gì trùng, ta băm mật khẩu và
            # lưu dữ liệu vào bảng thể hiện đây là người dùng mới
            hashed_password: str = generate_password_hash(password).decode("utf-8")
            new_user: Users = Users(username=username, password=hashed_password, email=email)
            db.session.add(new_user)
            db.session.commit()
        except ValueError as v:
            error: str = v.args[0]
            return render_template("register.html", error=error)

        return redirect(url_for("login"))

    return render_template("register.html")


# Hàm sử lý yêu cầu đăng nhập
@app.route("/login", methods=["GET", "POST"])
def login() -> str:
    if(request.method == "POST"):
        try:
            # Lấy các thông tin cần thiết
            username: str = request.form.get("username")
            password: str = request.form.get("password")

            # Trường hợp người dùng có thông qua proxy để chỉnh sửa yêu cầu
            if(not username or not password):
                raise ValueError("Username and password cannot be blank")

            # Ta phải truy vấn tất cả các cột vì cần phải
            # lấy 1 instance của người dùng đó, sau đó mới
            # có thể truyền vào hàm login_user được
            user: Optional[Users] = db.session.query(Users).from_statement(
                                       text(query_search_user)
                                    ).params(username=username).one_or_none()

            # Nếu tìm thấy user và mã băm của mật khẩu đầu vào
            # khớp với trong cldl thì cho vào
            if(user and check_password_hash(user.password, password)):
                # Clear session trước khi đăng kí
                session.clear()

                # Đặt giá trị này thành True để phiên hiện tại có tuổi thọ
                session["permanent"] = True   

                # Đăng nhập cho người dùng 
                login_user(user)
                return redirect(url_for("index"))
            else:
                error: str = "Invalid username or password"
                return render_template("login.html", error=error)
        except ValueError as v:
            error: str = v.args[0]
            return render_template("login.html", error=error)

    return render_template("login.html")


# Trường hợp người dùng chỉ đi vào đường link sạch
@app.route("/")
def index() -> str:
    return redirect(url_for("start"))


# Trang mở đầu, truy cập sau khi đăng nhập xong
# Bao gồm chức năng chọn độ khó cùng với thay đổi email và
# đăng xuất
@app.route("/start", methods=["GET", "POST"])
@login_required
def start() -> str:
    if(request.method == "POST"):
        try:
            session["difficulty"] = request.form.get("difficulty")
            return redirect(url_for("game_initialization"))
        except:
            return "No"
        
    return render_template("start.html")


# Phần khởi tạo trò chơi chính
@app.route("/game")
def game_initialization() -> str:
    try:
        # Lấy độ khó cho game 
        mode: Difficulty | None = Difficulty.from_string(session.get("difficulty"))

        # Độ lớn của bãi mìn và số lượng mìn
        size: str = FIELD_PARA[mode]["size"]
        booms: str = FIELD_PARA[mode]["mines"]

        # Đặt biến chứa số lượng ô đã đào và số lượng cờ đã cắm
        session["revealed_grid"] = 0
        session["flaged_grid"] = 0

        # Đặt biến chứa số lượng ô cần đào và số lượng cờ cần cắm
        # để thắng
        session["revealed_wcondition"] = size ** 2 - booms
        session["flaged_wcondition"] = booms
        
        # Khởi tạo bãi mìn và mảng chứa vị trí của bom
        field: list[list[list[int | str, int]]] = [[[0, Grid_status.NOT_REVEAL.value] for _ in range(size)] for _ in range(size)]
        booms_pos: list[tuple[int, int]] = []

        # Đặt bom ngẫu nhiên
        while(booms):
            row: int = ran_int(size)
            column: int = ran_int(size)

            # Nếu trùng thì bỏ qua
            if(field[row][column][0] == 'B'):
                continue
            
            # Đặt bom và thêm vị trí vào danh sách
            field[row][column][0] = 'B'
            booms_pos.append((row, column))
            booms -= 1

        # Xác định giá trị của các ô sau khi bom đã được đặt
        for row, column in booms_pos:
            # Với mỗi vị trí của quả bom, các ô xung quang nếu không phải
            # là bom thì tăng lên 1 đơn vị
            for r, c in directions:
                adj_row: int = row + r
                adj_col: int = column + c

                if(0 <= adj_row < size 
                   and 0 <= adj_col < size 
                   and field[adj_row][adj_col][0] != 'B'):
                    field[adj_row][adj_col][0] += 1
        
        # Gán chiều dài và bãi mìn với session tương ứng
        session["size"] = size
        session["field"] = field
        return render_template("game.html")
    
    except Exception as e:
        print(f"Error: {e}")
        return str(e)
    

# Chức năng xử lý khi đào hoặc đặt bom
@app.route("/dig", methods=["POST"])
def dig_a_grid() -> str:
    try:
        # Lấy vị trí ô người dùng chọn và việc người dùng có định cắm
        # cờ hay không
        ans: dict[str, bool | str] = request.json
        row: int = int(ans.get("row"))
        column: int = int(ans.get("column"))
        
        # Lấy bãi mìn từ session
        field: list[list[list[int, int]]] = session.get("field")
        # Ta không thể gán trực tiếp vào session do với các kiểu dữ liệu
        # bậc cao như list, giá trị được dữ nguyên sau khi kết thúc hàm
        
        # Lấy giá trị trạng thái của ô được chọn hiện tại
        grid_status: int = field[row][column][1]
        
        # Nếu người dùng cắm cờ
        if(ans.get("flag")):
            # Nếu ô đó đã được cắm rồi thì bỏ cờ
            if(grid_status == Grid_status.FLAGED.value):
                field[row][column][1] = Grid_status.NOT_REVEAL.value
                session["flaged_grid"] -= 1
            
            # Nếu chưa được cắm thì thêm cơ
            elif(grid_status == Grid_status.NOT_REVEAL.value):
                field[row][column][1] = Grid_status.FLAGED.value
                session["flaged_grid"] += 1

            # Cập nhật lại bãi mìn và trả về việc đã cắm được cờ và
            # đã thỏa mãn điều kiện chiến thắng chưa
            session["field"] = field 
            return dumps({
                "is_flag": ans.get("flag"), 
                "is_win": (session.get("revealed_grid") == session.get("revealed_wcondition")
                           and session.get("flaged_grid") == session.get("flaged_wcondition"))
                })
        
        # Nếu người dùng đào 1 ô, khi và chỉ khi ô đó chưa được cắm cờ
        elif(grid_status != Grid_status.FLAGED.value):
            # Đánh dấu ô đó đã được đào
            field[row][column][1] = Grid_status.REVEALED.value
            session["revealed_grid"] += 1

            # Khởi tạo phản hồi bao gồm giá trị của ô đó, các ô lân cận có
            # thể được mở theo và đã thỏa mãn điều kiện chiến thắng chưa
            resp: dict[str, bool | str | list[tuple[int, int]]] = {
                "is_flag": ans.get("flag"),
                "grid_val": field[row][column][0],
                "grid_to_unlock": [],
                "is_win": (session.get("revealed_grid") == session.get("revealed_wcondition")
                           and session.get("flaged_grid") == session.get("flaged_wcondition"))
            }

            # Nếu mà ô được chọn có giá trị bằng 0, tiến hành tìm các ô 
            # lân cận có thể được mở theo, sử dụng giải thuật BFS 
            if(not resp.get("grid_val")):
                # Khởi tạo stack
                stack: Stack = Stack()

                # Thêm ô đó vào trong stack
                stack.push((row, column))

                # Cho đến khi stack trống
                while(not stack.is_empty()):
                    # Lấy ô từ đỉnh stack ra
                    cur_row, cur_column = stack.pop()

                    # Xét lần lượt các ô xung quanh ô được chọn đó
                    for r, c in directions:
                        adj_row: int = cur_row + r
                        adj_col: int = cur_column + c
                        
                        if(0 <= adj_row < session.get("size") and 0 <= adj_col < session.get("size")):
                            # Lấy tình trạng của ô lân cận đó
                            grid_status: int = field[adj_row][adj_col][1]

                            # Nếu ô đó chưa được động vào thì ta đặt lại là ô đó
                            # đã được đông vào rồi và thêm nó vào danh sách 
                            # các ô cần được mở
                            if(grid_status == Grid_status.NOT_REVEAL.value):
                                field[adj_row][adj_col][1] = Grid_status.REVEALED.value
                                session["revealed_grid"] += 1
                                adj_grid_val: int = field[adj_row][adj_col][0]
                                
                                # Thêm đồng thời cả vị trí và giá trị của ô đó
                                resp["grid_to_unlock"].append((adj_row, adj_col, adj_grid_val))

                                # Nếu ô được xét tới lại có giá trị bằng 0 thì ta thêm nó vào
                                # stack để xét tiếp
                                if(not adj_grid_val):
                                    stack.push((adj_row, adj_col))
            
            # Cập nhật lại bãi mìn và gửi phản hồi đi
            session["field"] = field 
            return dumps(resp)
        
        # Trường hợp cố tình đào 1 ô được cắm cờ thì sẽ trả về phản hồi này
        return dumps({"No": "No"})
        
    except Exception as e:
        print(f"Error: {e}")
        return dumps({"error": str(e)})


# Đăng xuất
@app.route("/logout")
@login_required
def logout() -> str:
    # Đăng xuất người dùng, xóa toàn bộ các giá trị được 
    # lưu tại session
    logout_user()
    session.clear()

    # Chuyển hướng về trang đăng nhập
    return redirect(url_for("login"))


# Thay đổi email của 1 người
@app.route("/change_email", methods=["GET", "POST"])
@login_required
def change_email() -> str:
    if(request.method == "POST"): 
        try:
            # Đầu tiên lấy email mới từ form
            new_email: str = request.form.get("email")

            # Kiểm tra xem có ai lấy email này chưa
            if(db.session.execute(text(query_check_email).params(email=new_email)).first()):
                mess: str = "The email has already been used by another user!"
                return render_template("change_email.html", mess=mess)

            # Sau đó lấy instance người dùng tương ứng
            user_to_update: Users = db.session.get(Users, current_user.id)

            # Gán giá trị email mới cho người dùng đó
            user_to_update.email = new_email

            # Gửi truy vấn cập nhật lên máy chủ
            db.session.commit()
        except ValueError as v:
            mess: str = v.args[0]
            return render_template("change_email.html", mess=mess)

        mess: str = "Email has been changed successfully!"
        return render_template("change_email.html", mess=mess)

    return render_template("change_email.html")


# Lệnh tạo csdl
@app.cli.command("init-db")
def init_db() -> None:
    with app.app_context():
        db.create_all()

        # Tạo 2 người dùng để test
        db.session.add(Users(username="wiener", password=generate_password_hash("Peter123456!").decode("utf-8"), email="winner@test.com"))
        db.session.add(Users(username="carlos", password=generate_password_hash("Monoya12345!").decode("utf-8"), email="peter@test.com"))
        db.session.commit()


# Lệnh phụ để tiện cho việc kiểm tra 1 số thứ
@app.cli.command("test")
def test() -> None:
    pass

# flask --app app.py init-db
# flask --app app.py run
# Lệnh đầu tiên là dùng để tạo cơ sở dữ liệu, lệnh sau để chạy 
# ứng dụng