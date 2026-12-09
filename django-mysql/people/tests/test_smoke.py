from django.db import connection


def test_database_is_mysql_8(db):
    assert connection.vendor == "mysql"
    assert not connection.mysql_is_mariadb
    assert connection.mysql_version >= (8, 4)
