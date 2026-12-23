"""Terjemahkan kegagalan aplikasi dan SQLite ke respons JSON yang seragam."""

import sqlite3

from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def invalid(message="Periksa kolom permintaan."):
    raise ApiError(422, "VALIDATION_ERROR", message)


def register_errors(app):
    @app.errorhandler(ApiError)
    def api_error(err):
        return {"error": {"code": err.code, "message": err.message}}, err.status

    @app.errorhandler(sqlite3.IntegrityError)
    def integrity(err):
        code = str(err)
        if code.startswith("UNIQUE constraint failed: tickets.user_id, tickets.service_id"):
            code = "DUPLICATE_SERVICE"
        if code not in {
            "QUOTA_FULL",
            "DUPLICATE_SERVICE",
            "STALE_VERSION",
            "SCHEDULE_OVERLAP",
            "SERVICE_IN_USE",
            "INVALID_STATE",
        }:
            code = "CONFLICT"
        return api_error(ApiError(409, code, "Perubahan bertentangan dengan data yang tersimpan."))

    @app.errorhandler(sqlite3.OperationalError)
    def unavailable(_err):
        return api_error(ApiError(503, "SERVICE_UNAVAILABLE", "Penyimpanan tidak tersedia."))

    @app.errorhandler(HTTPException)
    def http_error(err):
        if err.code in (400, 415):
            return api_error(ApiError(422, "VALIDATION_ERROR", "JSON tidak valid."))
        return api_error(
            ApiError(
                err.code, err.name.upper().replace(" ", "_"), "Permintaan tidak dapat diproses."
            )
        )

    @app.errorhandler(Exception)
    def unexpected(err):
        if app.testing:
            raise err
        app.logger.error("Kesalahan internal (%s)", type(err).__name__)
        return api_error(ApiError(500, "INTERNAL_ERROR", "Terjadi kesalahan internal."))
