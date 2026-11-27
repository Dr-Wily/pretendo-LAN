#!/usr/bin/env bash
# Pretendo LAN : remplace scripts/internal/update-miiverse-endpoints.sh d'upstream (copié par l'installateur
# avant setup.sh). Écrit les adresses Miiverse données aux consoles (« endpoints ») directement dans MongoDB.
# Le script d'upstream les écrit depuis le conteneur miiverse-api ; celui de Pretendo LAN (juxtaposition)
# a besoin de environment/juxtaposition.local.env, créé APRÈS setup.sh avec les secrets qu'il génère :
# sur une machine neuve, setup.sh échouait (« env file … juxtaposition.local.env not found »).
# Mêmes documents que scripts/run-in-container/update-miiverse-endpoints.js d'upstream.

# shellcheck source=./framework.sh
source "$(dirname "$(realpath "$0")")/framework.sh"
parse_arguments "$@"

print_info "Setting up Pretendo Miiverse endpoints database (Pretendo LAN: written directly to MongoDB)..."

compose_no_progress up -d mongodb
run_command_until_success "Waiting for MongoDB to be ready..." 10 \
    docker compose exec mongodb mongosh --eval "db.adminCommand('ping')"

run_verbose docker compose exec mongodb mongosh --quiet pretendo_miiverse --eval '
db.endpoints.deleteMany({});
for (const level of ["prod", "test", "dev"]) {
    db.endpoints.insertOne({
        status: 0, server_access_level: level, topics: true, guest_access: true,
        host: "api.olv.pretendo.cc", api_host: "api.olv.pretendo.cc",
        portal_host: "portal.olv.pretendo.cc", n3ds_host: "ctr.olv.pretendo.cc", __v: 0
    });
}
if (db.endpoints.countDocuments({}) !== 3) { quit(1); }'

print_success "Miiverse endpoints database is set up."
