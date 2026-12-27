from automation import click, write

def sign_in(operator, password):
    write("web.username", operator)
    write("web.password", password)
    click("web.sign_in")
