#!/bin/sh
set -eu

create_service() {
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v role="$1" -v schema="$2" -v password="$3" <<'SQL'
CREATE ROLE :"role" LOGIN PASSWORD :'password';
CREATE SCHEMA :"schema" AUTHORIZATION :"role";
ALTER ROLE :"role" SET search_path = :"schema";
SQL
}

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -c "REVOKE CREATE ON SCHEMA public FROM PUBLIC;"

create_service auth_svc auth "$AUTH_DB_PASSWORD"
create_service profile_svc profile "$PROFILE_DB_PASSWORD"
create_service matching_svc matching "$MATCHING_DB_PASSWORD"
create_service chat_svc chat "$CHAT_DB_PASSWORD"
