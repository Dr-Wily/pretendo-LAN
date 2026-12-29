# Pretendo LAN : fichier de mise à jour demandé à Nintendo et enregistré (inclus deux fois par
# zz-pretendo-lan-maj.conf : premier et second essai). Le fichier entier est demandé, pour l'enregistrer ;
# nginx découpe la partie voulue par la console.
proxy_pass http://$maj_amont;
proxy_set_header Host $maj_amont;
proxy_set_header Range "";
proxy_force_ranges on;
proxy_connect_timeout 5s;
proxy_read_timeout 60s;
proxy_store on;
proxy_store_access user:rw group:rw all:r;
proxy_temp_path /var/lib/pretendo-maj/.tmp;
