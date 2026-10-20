package services.payment_service;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.SQLException;

public class db_payment {
    private static final String URL = "jdbc:postgresql://localhost:5432/db_payment";
    private static final String USER = "postgres";
    private static final String PASS = "123456";

    public static Connection getConnection() {
        try {
            Class.forName("org.postgresql.Driver");
            return DriverManager.getConnection(URL, USER, PASS);
        } catch (ClassNotFoundException e) {
            return null;
        } catch (SQLException e) {
            return null;
        }
    }
}
