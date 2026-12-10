#!/usr/bin/env python3
"""Builds the short talk "The agent killed the DevOps Star" in English and Spanish.

Single source: the text of both languages lives in TEXT below, the drawing in the
slide functions. Same block style as the hand-built proposal diagrams
(docs/*/proposals/sonarqube-qa/diagrams/20-*.py): 1920x1080, white background,
blocks with a coloured header band and a numbered circle.

Outputs, per language (en/, es/):
  slides/0N.svg                       one SVG per slide
  agent-killed-the-devops-star.html     self-contained deck, SVG inline, speaker notes
  agent-killed-the-devops-star.pptx     one 1920x1080 image per slide, notes included
  agent-killed-the-devops-star.pdf      vector, one 16:9 page per slide, no notes

usage: python3 build.py [--no-raster]   (--no-pptx is an alias: skips the PPTX and the PDF)
Requires python-pptx and the Playwright Chromium (to rasterise the slides and print the PDF).
"""
import json, os, subprocess, sys, tempfile
from xml.sax.saxutils import escape as e

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "agent-killed-the-devops-star"
W, H = 1920, 1080
FONT = "'Inter','Segoe UI','Helvetica Neue',Arial,sans-serif"
MONO = "'JetBrains Mono','SFMono-Regular',Consolas,monospace"
TXT = "#1f2937"; SUB = "#4b5563"; INK = "#1f2937"
pal = {'fund': ('#eaf1ff', '#2563eb'), 'prot': ('#fff5e6', '#c2410c'), 'app': ('#e9f7ee', '#15803d'),
       'ops': ('#f4ecff', '#7e22ce'), 'plat': ('#f3f4f6', '#6b7280'), 'out': ('#ecfeff', '#0e7490')}
OLD = 'prot'   # classic profiles: orange, everywhere
NEW = 'fund'   # new profiles: blue, everywhere (pair validated for CVD and contrast)
WARN = []
TOTAL = 14

# ---------------------------------------------------------------- references
# (organisation, [(title, shown URL, full URL)]). Checked on 10/12/2026: every full URL answered 200,
# except Palantir's blog, which refuses automated fetches; its own job posting carries the definition.
# The IBM IBV study and the Red Hat article were added the same day and read through a web fetch, not a status check.
def _refs(t):
    A = 'https://www.anthropic.com/engineering/'
    N = 'https://newsroom.accenture.com/news/'
    I = 'https://www.ibm.com/think/topics/'
    return [
        ('Anthropic', [
            ('Building effective agents (2024)', 'anthropic.com/engineering/building-effective-agents', A + 'building-effective-agents'),
            ('Demystifying evals for AI agents (2026)', 'anthropic.com/engineering/demystifying-evals-…', A + 'demystifying-evals-for-ai-agents'),
            (t['cc'], 'code.claude.com/docs/en/best-practices', 'https://code.claude.com/docs/en/best-practices')]),
        ('OpenAI', [
            ('What FDE means at OpenAI (2026)', 'openai.com/index/forward-deployed-engineering-means', 'https://openai.com/index/forward-deployed-engineering-means/')]),
        ('Palantir', [
            ('Dev versus Delta: Demystifying Engineering Roles', 'blog.palantir.com', 'https://blog.palantir.com/'),
            (t['fdse'], 'jobs.lever.co/palantir', 'https://jobs.lever.co/palantir')]),
        ('Google', [
            (t['sre'], 'sre.google/sre-book/introduction', 'https://sre.google/sre-book/introduction/'),
            ('ReAct: Synergizing Reasoning and Acting (2022)', 'research.google/blog/react-synergizing-…', 'https://research.google/blog/react-synergizing-reasoning-and-acting-in-language-models/'),
            ('DORA 2025: State of AI-assisted Software Dev.', 'dora.dev/dora-report-2025', 'https://dora.dev/dora-report-2025/')]),
        ('IBM · Red Hat', [
            ('What is DevOps? · What is platform engineering?', 'ibm.com/think/topics/devops · …/platform-engineering', I + 'devops'),
            ('What are AI agents?', 'ibm.com/think/topics/ai-agents', I + 'ai-agents'),
            ('Agent Development Lifecycle (ADLC)', 'ibm.com/think/topics/agent-development-lifecycle-adlc', I + 'agent-development-lifecycle-adlc'),
            (t['ibv'], 'newsroom.ibm.com · 8/6/2026', 'https://newsroom.ibm.com/2026-06-08-new-ibm-study-finds-cios-and-ctos-face-growing-ai-control-gap-as-enterprise-deployment-scales'),
            (t['rh'], 'redhat.com/en/blog/what-is-solutions-architect', 'https://www.redhat.com/en/blog/what-is-solutions-architect')]),
        ('Accenture', [
            (t['acn1'], 'newsroom.accenture.com · 9/12/2025', N + '2025/accenture-and-anthropic-launch-multi-year-partnership-to-drive-enterprise-ai-innovation-and-value-across-industries'),
            (t['acn2'], 'newsroom.accenture.com · 2026', N + '2026/servicenow-and-accenture-launch-forward-deployed-engineering-program-to-scale-agentic-ai-across-the-enterprise'),
            (t['acn3'], 'newsroom.accenture.com · 2026', N + '2026/accenture-launches-forward-deployed-engineering-program-with-workday-to-reinvent-work-for-the-agentic-ai-era')]),
    ]
REFS_ES = _refs({'cc': 'Claude Code: buenas prácticas', 'fdse': 'Oferta: Forward Deployed Software Engineer',
                 'sre': 'Site Reliability Engineering, cap. 1 (2016)',
                 'ibv': 'IBM IBV: la brecha de control de la IA (2026)', 'rh': 'Red Hat: ¿qué es un solutions architect? (2021)',
                 'acn1': 'Accenture y Anthropic: 30.000 formados en Claude',
                 'acn2': 'Programa FDE con ServiceNow (mayo 2026)', 'acn3': 'Programa FDE con Workday (octubre 2026)'})
REFS_EN = _refs({'cc': 'Claude Code: best practices', 'fdse': 'Job posting: Forward Deployed Software Engineer',
                 'sre': 'Site Reliability Engineering, ch. 1 (2016)',
                 'ibv': 'IBM IBV: the AI control gap (2026)', 'rh': 'Red Hat: What is a solutions architect? (2021)',
                 'acn1': 'Accenture and Anthropic: 30,000 trained on Claude',
                 'acn2': 'FDE programme with ServiceNow (May 2026)', 'acn3': 'FDE programme with Workday (October 2026)'})

# ---------------------------------------------------------------- text
TEXT = {
 'es': {
  'lang': 'es', 'deck': 'El agente mató a la DevOps Star',
  's1': {'title': ['El agente mató a', 'la DevOps Star'],
         'sub': 'Los agentes se quedan con las tareas; los perfiles cambian'},
  'imported': {'date': '09/12/2026', 'tr': {}},
  'src_word': 'Fuente',
  'defs': {'title': '¿Qué es un agente?',
         'sub': 'Las definiciones de referencia, antes de hablar de quién mató a quién',
         'cards': [('Agente', 'Anthropic', 'Un sistema en el que el LLM dirige su propio proceso y decide qué herramientas usar'),
                   ('Workflow', 'Anthropic', 'LLM y herramientas orquestados por rutas de código definidas de antemano'),
                   ('Agente, según IBM', 'IBM', 'Hace tareas de forma autónoma para un usuario o un sistema y diseña su propio workflow. Llamar a herramientas no basta')],
         'bubble': ['Yo elijo el', 'siguiente paso'],
         'react_title': 'Cómo trabaja: el patrón ReAct (razonar + actuar)',
         'react_sub': 'Alterna pensar y usar herramientas, y cada resultado decide el siguiente paso',
         'react_src': 'Princeton y Google Research, ReAct (2022)',
         'react': [('Objetivo', 'lo pide una persona', '«arregla el test que falla»', 'plat'),
                   ('Razonar', 'Thought', '«el fallo está en el parser»', NEW),
                   ('Actuar', 'Action: una herramienta', 'pytest tests/test_parser.py', NEW),
                   ('Observar', 'Observation', '1 failed: línea 42', NEW),
                   ('Responder', 'el resultado', 'abre el PR con el arreglo', 'app')],
         'react_loop': 'se repite: cada observación alimenta el siguiente paso'},
  's2': {'title': 'Los clásicos: lo que ya sabemos hacer',
         'sub': 'Cuatro perfiles que maduraron entre 2009 y 2022: automatizar, fiabilizar, dar plataforma, diseñar la solución',
         'labels': ['ARTEFACTO', 'SE MIDE POR', 'HÁBITAT', 'LEMA'],
         'cards': [
           ('DevOps Engineer', 'Combina y automatiza el trabajo de Dev y Ops', ['pipelines CI/CD e IaC', 'lead time · deploys por día', 'entre Dev y Ops', '«You build it, you run it»'], 'IBM', 'El equipo que construye el software también lo despliega y lo opera'),
           ('SRE', 'Lo que pasa cuando un ingeniero de software diseña operaciones', ['SLO, runbooks, postmortems', 'error budget · MTTR', 'producción, on-call', '«Hope is not a strategy»'], 'Google SRE Book', 'Automatiza la operación y pacta la fiabilidad con SLO'),
           ('Platform Engineer', 'Construye la plataforma interna (IDP) como producto', ['golden paths, portal, módulos', 'adopción · cognitive load', 'el equipo de plataforma', '«Self-service con guardrails»'], 'IBM', 'Da a los equipos caminos preparados para desplegar sin tickets'),
           ('Solutions Architect', 'Diseña la solución que se vende al cliente', ['demo, propuesta, diagramas', 'preventa ganada · adopción', 'entre ventas y el cliente', '«Depende»'], 'Red Hat', 'Traduce el problema a arquitectura; la vende y la defiende')],
         'bubble': ['Yo automatizaba', 'antes de que', 'fuera cool'],
         'tl_title': 'Cómo llegaron',
         'tl': [('2009', 'DevOpsDays en Gante'), ('2016', 'el libro de SRE de Google'), ('2019', 'Team Topologies'), ('2022', 'auge de platform engineering')]},
  'accel': {'title': 'Aceleracionismo: la IA acelera el ciclo y la empresa',
         'sub': 'Cuando escribir código cuesta casi nada, el cuello de botella se mueve, y los roles clásicos con él',
         'cols': [('En el ciclo de vida', 'out', ['Escribir código deja de ser lo caro: lo caro es especificar y revisar',
                                                   'Más cambios por día: más throughput y, sin guardrails, más inestabilidad',
                                                   'La verificación (tests, evals, políticas) es la puerta de producción'], 'Google DORA 2025'),
                  ('En la empresa', 'app', ['Equipos pequeños hacen más: cambia cómo se dimensiona y se presupuesta',
                                            'La IA llega antes que la gobernanza: agentes sin identidad ni dueño',
                                            'El valor no está en la demo, sino en llevarla a producción'], 'IBM IBV 2026')],
         'acc_title': 'Aceleracionismo',
         'acc_def': 'Acelerar el cambio tecnológico en lugar de frenarlo',
         'gauge': ['meses', 'semanas', 'días', 'horas'],
         'acc_q': 'La pregunta no es si acelerar, sino con qué frenos',
         'roles_title': 'Por qué obliga a cambiar los roles clásicos',
         'roles': [('DevOps Engineer', 'el agente ya escribe el pipeline', 'gobierna lo que el agente cambia'),
                   ('SRE', 'más cambios de los que cabe revisar a mano', 'fiabilidad medida también con evals'),
                   ('Platform Engineer', 'su nuevo usuario es un agente', 'guardrails para personas y agentes'),
                   ('Solutions Architect', 'la demo ya la hace el modelo', 'valor en producción, con el cliente')]},
  's3': {'title': 'Los nuevos: lo que el mercado pide ahora',
         'sub': 'Llegan con los LLM y los agentes de código: el trabajo se mueve hacia el cliente y hacia la especificación',
         'labels': ['ARTEFACTO', 'SE MIDE POR', 'HÁBITAT', 'LEMA'],
         'cards': [
           ('FDE', 'Un cliente, muchas capacidades: lleva la IA a producción', ['prototipo → producción, in situ', 'casos de uso vivos · valor', 'la oficina del cliente', '«Menos slides, más deploys»'], 'Palantir, OpenAI, Anthropic'),
           ('Ingeniero SDD', 'Spec-Driven Development: la spec es el código fuente', ['specs, criterios, planes', 'tareas sin rework', 'el repo y sus agentes', '«Sin spec, no existe»'], 'GitHub Spec Kit · AWS Kiro'),
           ('AI Platform Engineer', 'Plataforma para modelos y agentes', ['gateway de modelos, MCP', 'coste por token · aislamiento', 'plataforma, otra vez', '«Un agente es un tenant más»'], 'Google DORA 2025'),
           ('Eval Engineer', 'Mide si el agente acierta: tareas, graders y resultados', ['evals, datasets, contexto', 'pass rate · regresiones', 'entre producto y datos', '«Sin eval no hay release»'], 'Anthropic')],
         'bubble': ['Yo escribo la spec;', 'el código lo escribe', 'mi colega'],
         'tl_title': 'Cómo llegaron',
         'tl': [('2010s', 'Palantir y sus «Deltas»'), ('2024', 'MCP, de Anthropic'), ('2025', 'OpenAI crea su equipo FDE'), ('2026', 'Accenture lanza sus programas FDE')]},
  's4': {'title': 'Cara a cara',
         'sub': 'El mismo oficio con otro centro de gravedad: de dentro de casa a casa del cliente',
         'h_axis': 'Eje', 'h_old': 'Clásicos', 'h_new': 'Nuevos',
         'rows': [('Dónde trabaja', 'el equipo y el cluster', 'el cliente y el agente'),
                  ('Artefacto', 'pipeline, módulo, propuesta', 'spec, eval, integración'),
                  ('Su cliente', 'desarrolladores internos', 'negocio y usuario final'),
                  ('Se mide por', 'DORA, SLO, coste', 'valor, pass rate, rework'),
                  ('Riesgo típico', 'burocracia de plataforma', 'la demo que nunca llega a prod'),
                  ('Quién escribe código', 'personas', 'personas y agentes')],
         'chart': 'Peso de cada habilidad (1 a 5)',
         'skills': ['Código', 'Infraestructura', 'Operación', 'Trato con cliente', 'Especificación', 'LLM y agentes'],
         'v_old': [4, 5, 5, 2, 3, 1], 'v_new': [3, 3, 3, 5, 5, 5],
         'note': 'Opinión del ponente, no una encuesta',
         'band': ['La pregunta no es «¿qué perfil sobrevive?»', 'sino «¿dónde pongo mi próxima hora de aprendizaje?»']},
  'sdlc': {'title': 'Cómo ha cambiado el SDLC',
         'sub': 'Las fases siguen ahí; cambia quién hace cada una y dónde está el cuello de botella',
         'lane_old': 'Clásico', 'lane_new': 'Con agentes',
         'old': [('Requisitos', 'documento', 'negocio'), ('Diseño', 'ADR, diagramas', 'arquitecto'), ('Código', 'commits, PR', 'desarrollo'),
                 ('Build y CI', 'pipeline', 'DevOps'), ('Test', 'suite, QA', 'QA'), ('Deploy', 'release', 'DevOps'), ('Operar', 'SLO, on-call', 'SRE')],
         'new': [('Intención', 'el problema real', 'FDE y cliente'), ('Spec', 'criterios, plan', 'ingeniero SDD'), ('Implementar', 'código, IaC', 'agente'),
                 ('Verificar', 'tests y evals', 'agente + evals'), ('Revisar', 'el PR', 'una persona'), ('Deploy', 'pipeline con gates', 'plataforma'), ('Observar', 'traces, coste', 'AI Platform, SRE')],
         'loop': 'lo que falla vuelve a la spec, no solo al código',
         'src': 'IBM, Agent Development Lifecycle (ADLC) · Anthropic, Claude Code: explorar → planificar → codificar → commit',
         'insights': [('El cuello de botella cambia', 'de escribir código a especificar y revisar'),
                      ('Más ciclos, más cortos', 'el agente itera; la persona decide'),
                      ('Spec y evals, al repo', 'versionadas junto al código, como la IaC')]},
  'devops': {'title': 'Cómo se transforma DevOps',
         'sub': 'Del que escribe el pipeline al que diseña los guardrails por los que pasan personas y agentes',
         'cols': [('Deja de hacer', OLD, ['escribir YAML a mano', 'ser el gatekeeper manual del pipeline', 'cerrar tickets de «créame un entorno»', 'aprobar deploys por intuición']),
                  ('Sigue haciendo', 'app', ['IaC en git, revisada', 'observabilidad y on-call', 'seguridad de la supply chain', 'diseñar para el fallo']),
                  ('Empieza a hacer', NEW, ['evals como gate en el pipeline', 'identidad y permisos para agentes', 'specs de plataforma que el agente ejecuta', 'coste por token y traces por agente'])],
         'bubble': ['Ahora reviso', 'los PR del agente'],
         'motto': 'La DevOps Star no se jubila: cambia de instrumento.',
         'src_col': 'IBM, ADLC sobre DevSecOps', 'src_chain': 'Google DORA 2025: la IA amplifica lo que ya hay',
         'chain_title': 'Tres mutaciones del mismo perfil',
         'chain': [('2009', 'DevOps', 'automatiza el camino a producción'), ('2022', 'Platform engineering', 'self-service con guardrails'), ('hoy', 'Plataforma agéntica', 'guardrails para personas y agentes')]},
  'platform': {'title': 'Cómo evoluciona el Platform Engineer',
         'sub': 'La idea no cambia, self-service con guardrails; cambia el usuario, que ahora también es un agente',
         'h_axis': 'Eje', 'h_old': 'Antes (2022)', 'h_new': 'Ahora',
         'rows': [('Golden paths', 'para desarrolladores', 'también para agentes: MCP, plantillas que ejecutan'),
                  ('Self-service', 'portal y self-service de entornos', 'gateway de modelos y sandboxes para su código'),
                  ('Identidad', 'personas y servicios', 'identidad, mínimos permisos y traces por agente'),
                  ('FinOps', 'coste de infraestructura', 'coste por token y por agente'),
                  ('Gates', 'tests y políticas', 'además, evals como gate del pipeline')],
         'bubble': ['Mi nuevo usuario', 'no toma café'],
         'dora': 'Google DORA 2025: ~90 % ya tiene plataforma interna, y su calidad decide cuánto rinde la IA',
         'band': ['El que mejor sale parado:', 'el agente no lo sustituye, es su nuevo usuario.']},
  's5': {'title': '¿Quién mató a quién?',
         'sub': 'Spoiler: el agente se quedó con las tareas, no con las personas. Cada perfil nuevo hereda de uno clásico',
         'pairs': [('Solutions Architect', 'demo y propuesta', 'en producción, in situ', 'FDE'),
                   ('DevOps Engineer', 'YAML a mano', 'spec que ejecuta el agente', 'Ingeniero SDD'),
                   ('Platform Engineer', 'golden path', 'agente con guardrails', 'AI Platform Engineer'),
                   ('SRE', 'SLO · postmortem', 'eval de regresión', 'Eval Engineer')],
         'h_old': 'De', 'h_mid': 'Lo que hereda → en qué se convierte', 'h_new': 'A',
         'bubble': ['Toma, la llave', 'de producción.', 'Cuídala.'],
         'band': ['Nadie murió: mutaron.', 'El agente escribe el YAML; la DevOps Star sigue on-call… y revisa los PR del agente.']},
  's6': {'title': 'Qué hacer el lunes',
         'sub': 'Tres movimientos para no acabar como la estrella de la radio',
         'cards': [('Escribe specs, no solo YAML', ['criterios de aceptación verificables', 'el agente implementa, tú revisas', 'la spec vive en el repo, versionada']),
                   ('Sal a ver al cliente', ['una semana con quien usa el sistema', 'mide valor, no solo métricas DORA', 'lleva la plataforma contigo']),
                   ('Trata al agente como un tenant', ['identidad propia, mínimos permisos', 'evals en el pipeline, como los tests', 'coste y traces por agente'])],
         'keep': 'Lo que no cambia', 'chips': ['IaC', 'observabilidad', 'seguridad', 'code review', 'on-call'],
         'bubble': ['Nos vemos', 'en producción'],
         'foot': 'Estado a diciembre de 2026 · ¿preguntas?'},
  'cv': {'title': '¿Quién soy?',
         'sub': 'Más de 25 años construyendo plataformas: infraestructura, cloud, DevOps y, ahora, IA',
         'name': 'Alejandro Escanero Blanco', 'role': 'Technology Architect Manager', 'org': 'Accenture · EMEA',
         'stats': [('25+', 'años en el sector'), (None, 'certificaciones')],
         'langs_label': 'Idiomas', 'langs': ['Español', 'Inglés'],
         'b_bg': 'Trayectoria',
         'bg': ['Arquitectura tecnológica: convierto las necesidades del negocio en la arquitectura de una plataforma y guío su construcción.',
                'Plataformas de infraestructura, cloud, DevOps y, hoy, IA generativa y agentes, del análisis al desarrollo.'],
         'b_skills': 'Competencias',
         'skills': ['Plataformas de agentes', 'Infraestructura: diseño y operación', 'Procesos DevOps', 'Diseño de la gestión del ciclo de vida del software', 'IaC y automatización', 'Microservicios',
                    'Kubernetes y cloud native', 'Go · Python', 'Multicloud: AWS · Azure · Google Cloud · Oracle', 'Observabilidad'],
         'b_exp': 'Experiencia seleccionada',
         'exp': [('Plataformas de IA', 'Creación de plataformas de agentes; arquitectura multicloud, multitenant y de seguridad; liderazgo técnico.'),
                 ('Banca', 'Modelo de despliegue del operador de Appian en varios OpenShift, y evaluación del ciclo de vida del software.'),
                 ('Telecomunicaciones', 'Arquitecto DevOps: Hyperledger, Kafka, Tekton y Jenkins en OpenShift y Google Cloud; observabilidad con Prometheus, Grafana y ELK.'),
                 ('Consultoría', 'Cloud Solution Architect: soluciones end-to-end y DevOps, on-premises y en cloud, y servicios gestionados.'),
                 ('Sector público', 'Infraestructura y procesos DevOps; cloud privada con vCloud y OpenStack; IaC con GitLab CI y Ansible.')],
         'b_cert': 'Certificaciones',
         'certs': [('Kubernetes', ['CKS', 'CKA']),
                   ('Google Cloud', ['Professional Cloud Architect']),
                   ('AWS', ['Solutions Architect Professional', 'Solutions Architect Associate', 'Developer', 'SysOps Administrator', 'Well-Architected Proficient']),
                   ('Microsoft Azure', ['Administrator Associate', 'Data Fundamentals']),
                   ('Oracle Cloud', ['AI Architect'])]},
  'refs': {'title': 'Referencias',
         'sub': 'Las definiciones de esta charla, en su fuente original (consultadas en diciembre de 2026)',
         'groups': REFS_ES},
  'notes': [
    'Bienvenida. Veinte minutos, tono distendido. El título juega con «Video Killed the Radio Star»: una tecnología nueva parece matar a la anterior. Aquí la tecnología es el agente, que ya escribe el YAML, los pipelines y la IaC que hicieron famosa a la DevOps Star. Los perfiles nuevos (FDE, SDD, plataforma de IA, evals) son la respuesta humana a ese cambio, no los asesinos. Si alguien dice que a DevOps ya lo mató Platform Engineering en 2022: tampoco murió entonces.',
    'Quién soy, en un minuto: más de 25 años en sistemas, plataformas, cloud y DevOps. Contad desde dónde miráis el tema: desde alguien que ha sido, y sigue siendo, esa DevOps Star.',
    'Antes de nada, qué es el asesino. Anthropic, en «Building effective agents», distingue el workflow, donde el código fija el camino, del agente, donde el LLM decide el siguiente paso y qué herramienta usar. IBM dice lo mismo con otras palabras: el agente diseña su propio workflow, y llamar a herramientas no basta para serlo. Abajo, cómo trabaja: el patrón ReAct, de un artículo de Princeton y Google Research de 2022. El agente alterna razonar (Thought), actuar con una herramienta (Action) y observar el resultado (Observation), y repite hasta resolverlo. El ejemplo es un agente de código, como Claude Code: piensa dónde está el fallo, ejecuta los tests, lee el error y, cuando pasan, abre el PR.',
    'Los cuatro perfiles que casi todo el público conoce, con su definición de referencia. DevOps, según IBM: combinar y automatizar el trabajo de desarrollo y de operaciones. SRE, según el libro de Google: lo que pasa cuando pides a un ingeniero de software que diseñe un equipo de operaciones. Platform engineering, según IBM: el IDP es el producto del equipo de plataforma. Solutions architect, según Red Hat: entiende el problema del cliente y recomienda la mejor solución. Preguntad a la sala cuántos se reconocen en cada tarjeta.',
    'Aceleracionismo. La palabra viene de la filosofía de los noventa y volvió en 2022 en Silicon Valley como «e/acc»: acelerar el cambio tecnológico en lugar de frenarlo. No hace falta comprar la ideología para ver el efecto: el ciclo de un cambio pasa de meses a horas. En el ciclo de vida, escribir código deja de ser lo caro y el cuello de botella se va a especificar, revisar y verificar. El informe DORA 2025 de Google lo mide: la IA sube el throughput, pero sin buenas prácticas sube también la inestabilidad. En la empresa, equipos más pequeños hacen más, y la IA entra antes que la gobernanza: en el estudio de 2026 del IBM Institute for Business Value, el 77 % de los responsables de tecnología dice que la adopción va por delante de su gobernanza. Por eso los clásicos no pueden quedarse quietos: el DevOps gobierna lo que el agente cambia, el SRE mide con evals, el Platform Engineer atiende a agentes y el Solutions Architect tiene que llevar la demo a producción. Eso es lo que da paso a los perfiles nuevos.',
    'Los perfiles nuevos. FDE: Palantir los llamó «Deltas» a principios de los 2010; un Dev hace una capacidad para muchos clientes, un Delta usa muchas capacidades para un cliente. OpenAI creó su equipo FDE a principios de 2025 para cerrar la distancia entre lo que el modelo parece capaz de hacer y lo que el cliente usa de verdad; Anthropic tiene FDE en su equipo Applied AI; y Accenture forma a 30.000 profesionales en Claude, incluidos sus FDE, y lanza programas FDE con ServiceNow y Workday. SDD: la spec es el artefacto principal y los agentes la implementan (Spec Kit de GitHub, Kiro de AWS). Eval, según Anthropic: una prueba para un sistema de IA, con tareas, graders y resultados. Recordad: los nombres cambian rápido, lo que importa es el artefacto.',
    'La tabla dice lo mismo que las dos diapositivas anteriores, por ejes. Las barras son una opinión, no datos de una encuesta: decidlo en voz alta. El mensaje es la última banda: elegir dónde invertir la siguiente hora de aprendizaje.',
    'El ciclo de vida no desaparece, cambia de forma. Arriba, el clásico: cada fase tiene un dueño humano y lo caro es escribir código. Abajo, con agentes: la persona aporta intención, spec y revisión; el agente implementa y verifica; y lo que falla vuelve a la spec. El cuello de botella pasa a ser especificar bien y revisar bien. IBM lo llama Agent Development Lifecycle; Anthropic recomienda en Claude Code explorar, planificar, codificar y hacer commit, con el plan separado de la ejecución.',
    'Qué le pasa al DevOps. Deja lo que el agente ya hace mejor o más barato, conserva lo que da fiabilidad y empieza con lo nuevo: el agente es un tenant más, con identidad, permisos, evals y coste. Es la tercera mutación del perfil: automatizar, dar plataforma y ahora poner guardrails a los agentes.',
    'El Platform Engineer es el clásico que mejor sale parado: el agente no lo sustituye, es su nuevo usuario. La idea sigue siendo self-service con guardrails, pero ahora los golden paths también los recorre un agente, que necesita identidad, sandboxes, un gateway de modelos, coste por token y evals como gate. El informe DORA 2025 de Google lo respalda: la IA amplifica lo que ya hay, y la calidad de la plataforma interna decide cuánto rinde.',
    'El agente se queda con tareas, no con perfiles. Cada perfil nuevo hereda de uno clásico. Al Solutions Architect, el que hacía la demo y la propuesta, lo sustituye el FDE, que la lleva a producción en casa del cliente. La DevOps Star deja de escribir YAML a mano y escribe la spec que el agente convierte en pipeline. El Platform Engineer pone guardrails también para agentes. El SLO del SRE se vuelve una eval que bloquea un release. Es una mutación, no un asesinato.',
    'Tres acciones concretas para la semana que viene, y lo que no cambia: infraestructura como código, observabilidad, seguridad, code review y on-call. Turno de preguntas.',
    'Las fuentes de cada definición, por organización, consultadas en diciembre de 2026. Los enlaces funcionan en el HTML. El artículo de Palantir está en su blog; su oferta de FDSE dice lo mismo en una línea.',
    'La licencia: CC BY-NC 4.0, y el crédito de la foto de la portada, «Steam Machine» de lopezlago, CC BY-SA 2.0. Los robots los he hecho yo con un modelo de imagen.'],
 },
 'en': {
  'lang': 'en', 'deck': 'The agent killed the DevOps Star',
  's1': {'title': ['The agent killed', 'the DevOps Star'],
         'sub': 'Agents take the tasks; profiles change'},
  'imported': {'date': '09/12/2026', 'tr': {
      'Información de Licencia': 'License information',
      'Presentación - CC BY-NC 4.0': 'Presentation - CC BY-NC 4.0',
      'Esta presentación está licenciada bajo Creative Commons Atribución-NoComercial 4.0 Internacional. Libre de compartir y adaptar con atribución y sin fines comerciales.':
          'This presentation is licensed under Creative Commons Attribution-NonCommercial 4.0 International. Free to share and adapt with attribution and for non-commercial purposes.',
      'Restricciones:': 'Restrictions:', ' Uso no comercial | ': ' Non-commercial use | ',
      'Requisitos:': 'Requirements:', ' Atribución del autor': ' Attribution to the author',
      'Imagen de Steam Machine - CC BY-SA 2.0': 'Steam Machine image - CC BY-SA 2.0',
      ' por lopezlago, disponible en Wikimedia Commons': ' by lopezlago, available on Wikimedia Commons',
      'Licenciada bajo Creative Commons Atribución-Compartir Igual 2.0. Imagen utilizada con crédito.':
          'Licensed under Creative Commons Attribution-ShareAlike 2.0. Image used with credit.'}},
  'src_word': 'Source',
  'defs': {'title': 'What is an agent?',
         'sub': 'The reference definitions, before we talk about who killed whom',
         'cards': [('Agent', 'Anthropic', 'A system where the LLM directs its own process and decides which tools to use'),
                   ('Workflow', 'Anthropic', 'LLMs and tools orchestrated through code paths defined in advance'),
                   ('Agent, per IBM', 'IBM', 'Performs tasks autonomously for a user or a system and designs its own workflow. Calling tools is not enough')],
         'bubble': ['I pick', 'the next step'],
         'react_title': 'How it works: the ReAct pattern (reason + act)',
         'react_sub': 'It alternates thinking and using tools, and each result decides the next step',
         'react_src': 'Princeton & Google Research, ReAct (2022)',
         'react': [('Goal', 'a person asks', '«fix the failing test»', 'plat'),
                   ('Reason', 'Thought', '«the bug is in the parser»', NEW),
                   ('Act', 'Action: a tool', 'pytest tests/test_parser.py', NEW),
                   ('Observe', 'Observation', '1 failed: line 42', NEW),
                   ('Answer', 'the result', 'opens the PR with the fix', 'app')],
         'react_loop': 'repeat: each observation feeds the next step'},
  's2': {'title': 'The classics: what we already know how to do',
         'sub': 'Four profiles that matured between 2009 and 2022: automate, make reliable, provide a platform, design the solution',
         'labels': ['ARTEFACT', 'MEASURED BY', 'HABITAT', 'MOTTO'],
         'cards': [
           ('DevOps Engineer', 'Combines and automates the work of Dev and Ops', ['CI/CD pipelines and IaC', 'lead time · deploys per day', 'between development and ops', '«You build it, you run it»'], 'IBM', 'The team that builds the software also deploys and runs it'),
           ('SRE', 'What happens when a software engineer designs operations', ['SLOs, runbooks, postmortems', 'error budget · MTTR', 'production, on call', '«Hope is not a strategy»'], 'Google SRE Book', 'Automates operations and agrees reliability through SLOs'),
           ('Platform Engineer', 'Builds the internal developer platform (IDP) as a product', ['golden paths, portal, modules', 'adoption · cognitive load', 'the platform team', '«Self-service with guardrails»'], 'IBM', 'Gives teams ready-made paths to ship without filing tickets'),
           ('Solutions Architect', 'Designs the solution sold to the customer', ['demo, proposal, diagrams', 'deals won · adoption', 'between sales and the customer', '«It depends»'], 'Red Hat', 'Turns the problem into architecture; sells and defends it')],
         'bubble': ['I automated', 'before it', 'was cool'],
         'tl_title': 'How they arrived',
         'tl': [('2009', 'DevOpsDays in Ghent'), ('2016', "Google's SRE book"), ('2019', 'Team Topologies'), ('2022', 'platform engineering takes off')]},
  'accel': {'title': 'Accelerationism: AI speeds up the lifecycle and the company',
         'sub': 'When writing code costs almost nothing, the bottleneck moves, and the classic roles move with it',
         'cols': [('In the lifecycle', 'out', ['Writing code stops being the expensive part: specifying and reviewing is',
                                               'More changes per day: more throughput and, without guardrails, more instability',
                                               'Verification (tests, evals, policies) becomes the gate to production'], 'Google DORA 2025'),
                  ('In the company', 'app', ['Small teams do more: sizing and budgeting change',
                                             'AI arrives before governance: agents with no identity and no owner',
                                             'The value is not in the demo but in taking it to production'], 'IBM IBV 2026')],
         'acc_title': 'Accelerationism',
         'acc_def': 'Speed technological change up instead of slowing it down',
         'gauge': ['months', 'weeks', 'days', 'hours'],
         'acc_q': 'The question is not whether to accelerate, but with what brakes',
         'roles_title': 'Why it forces the classic roles to change',
         'roles': [('DevOps Engineer', 'the agent already writes the pipeline', 'governs what the agent changes'),
                   ('SRE', 'more changes than anyone can review by hand', 'reliability measured with evals too'),
                   ('Platform Engineer', 'its new user is an agent', 'guardrails for people and agents'),
                   ('Solutions Architect', 'the model already does the demo', 'value in production, with the customer')]},
  's3': {'title': 'The new ones: what the market asks for now',
         'sub': 'They arrive with LLMs and coding agents: the work moves towards the customer and towards the spec',
         'labels': ['ARTEFACT', 'MEASURED BY', 'HABITAT', 'MOTTO'],
         'cards': [
           ('FDE', 'One customer, many capabilities: takes AI to production', ['prototype → production, on site', 'live use cases · value', "the customer's office", '«Fewer slides, more deploys»'], 'Palantir, OpenAI, Anthropic'),
           ('SDD Engineer', 'Spec-Driven Development: the spec is the source code', ['specs, criteria, plans', 'tasks with no rework', 'the repo and its agents', '«No spec, no feature»'], 'GitHub Spec Kit · AWS Kiro'),
           ('AI Platform Engineer', 'A platform for models and agents', ['model gateway, MCP, sandbox', 'cost per token · isolation', 'the platform team, again', '«An agent is just a tenant»'], 'Google DORA 2025'),
           ('Eval Engineer', 'Measures whether the agent succeeds: tasks, graders, outcomes', ['evals, datasets, context', 'pass rate · regressions', 'between product and data', '«No eval, no release»'], 'Anthropic')],
         'bubble': ['I write the spec;', 'my colleague', 'writes the code'],
         'tl_title': 'How they arrived',
         'tl': [('2010s', 'Palantir and its «Deltas»'), ('2024', "Anthropic's MCP"), ('2025', 'OpenAI builds its FDE team'), ('2026', 'Accenture launches FDE programmes')]},
  's4': {'title': 'Head to head',
         'sub': 'The same craft with a different centre of gravity: from in-house to the customer',
         'h_axis': 'Axis', 'h_old': 'Classic', 'h_new': 'New',
         'rows': [('Where they work', 'the team and the cluster', 'the customer and the agent'),
                  ('Artefact', 'pipeline, module, proposal', 'spec, eval, integration'),
                  ('Their customer', 'internal developers', 'business and end user'),
                  ('Measured by', 'DORA, SLOs, cost', 'value, pass rate, rework'),
                  ('Typical risk', 'platform bureaucracy', 'the demo that never ships'),
                  ('Who writes code', 'people', 'people and agents')],
         'chart': 'Weight of each skill (1 to 5)',
         'skills': ['Code', 'Infrastructure', 'Operations', 'Customer contact', 'Specification', 'LLMs and agents'],
         'v_old': [4, 5, 5, 2, 3, 1], 'v_new': [3, 3, 3, 5, 5, 5],
         'note': "The speaker's opinion, not a survey",
         'band': ['The question is not «which profile survives?»', 'but «where do I put my next hour of learning?»']},
  'sdlc': {'title': 'How the SDLC has changed',
         'sub': 'The phases are still there; what changes is who does each one and where the bottleneck sits',
         'lane_old': 'Classic', 'lane_new': 'With agents',
         'old': [('Requirements', 'document', 'business'), ('Design', 'ADRs, diagrams', 'architect'), ('Code', 'commits, PRs', 'developers'),
                 ('Build and CI', 'pipeline', 'DevOps'), ('Test', 'suite, QA', 'QA'), ('Deploy', 'release', 'DevOps'), ('Operate', 'SLOs, on-call', 'SRE')],
         'new': [('Intent', 'the real problem', 'FDE and customer'), ('Spec', 'criteria, plan', 'SDD engineer'), ('Implement', 'code, IaC', 'agent'),
                 ('Verify', 'tests and evals', 'agent + evals'), ('Review', 'the PR', 'a person'), ('Deploy', 'gated pipeline', 'platform'), ('Observe', 'traces, cost', 'AI platform, SRE')],
         'loop': 'what fails goes back to the spec, not only to the code',
         'src': 'IBM, Agent Development Lifecycle (ADLC) · Anthropic, Claude Code: explore → plan → code → commit',
         'insights': [('The bottleneck moves', 'from writing code to specifying and reviewing'),
                      ('More cycles, shorter ones', 'the agent iterates; the person decides'),
                      ('Specs and evals in the repo', 'versioned next to the code, like IaC')]},
  'devops': {'title': 'How DevOps transforms',
         'sub': 'From the one who writes the pipeline to the one who designs the guardrails people and agents go through',
         'cols': [('Stop doing', OLD, ['writing YAML by hand', 'being the manual pipeline gatekeeper', 'closing «give me an environment» tickets', 'approving deploys on gut feeling']),
                  ('Keep doing', 'app', ['IaC in git, reviewed', 'observability and on-call', 'supply-chain security', 'designing for failure']),
                  ('Start doing', NEW, ['evals as a gate in the pipeline', 'identity and permissions for agents', 'platform specs the agent executes', 'cost per token and traces per agent'])],
         'bubble': ['Now I review', "the agent's PRs"],
         'motto': 'The DevOps Star does not retire: it changes instruments.',
         'src_col': 'IBM, ADLC built on DevSecOps', 'src_chain': 'Google DORA 2025: AI amplifies what is there',
         'chain_title': 'Three mutations of the same profile',
         'chain': [('2009', 'DevOps', 'automates the path to production'), ('2022', 'Platform engineering', 'self-service with guardrails'), ('now', 'Agentic platform', 'guardrails for people and agents')]},
  'platform': {'title': 'How the Platform Engineer evolves',
         'sub': 'The idea does not change, self-service with guardrails; the user does, and it is now an agent too',
         'h_axis': 'Axis', 'h_old': 'Before (2022)', 'h_new': 'Now',
         'rows': [('Golden paths', 'for developers', 'for agents too: MCP, templates they execute'),
                  ('Self-service', 'portal and self-service environments', 'model gateway and sandboxes for their code'),
                  ('Identity', 'people and services', 'identity, least privilege and traces per agent'),
                  ('FinOps', 'infrastructure cost', 'cost per token and per agent'),
                  ('Gates', 'tests and policies', 'plus evals as a pipeline gate')],
         'bubble': ['My new user', 'drinks no coffee'],
         'dora': 'Google DORA 2025: ~90% already have an internal platform, and its quality decides what AI returns',
         'band': ['The one who comes out best:', 'the agent does not replace it, it is its new user.']},
  's5': {'title': 'Who killed whom?',
         'sub': 'Spoiler: the agent took the tasks, not the people. Each new profile inherits from a classic one',
         'pairs': [('Solutions Architect', 'demo, proposal', 'in production, on site', 'FDE'),
                   ('DevOps Engineer', 'YAML by hand', 'spec the agent runs', 'SDD Engineer'),
                   ('Platform Engineer', 'golden path', 'agent with guardrails', 'AI Platform Engineer'),
                   ('SRE', 'SLO · postmortem', 'regression eval', 'Eval Engineer')],
         'h_old': 'From', 'h_mid': 'What it inherits → what it becomes', 'h_new': 'To',
         'bubble': ['Here, the keys', 'to production.', 'Look after them.'],
         'band': ['Nobody died: they mutated.', "The agent writes the YAML; the DevOps Star is still on call… and reviews the agent's PRs."]},
  's6': {'title': 'What to do on Monday',
         'sub': 'Three moves so you do not end up as the radio star',
         'cards': [('Write specs, not just YAML', ['verifiable acceptance criteria', 'the agent implements, you review', 'the spec lives in the repo, versioned']),
                   ('Go and see the customer', ['a week with real users', 'measure value, not only DORA', 'take the platform with you']),
                   ('Treat the agent as a tenant', ['its own identity, least privilege', 'evals in the pipeline, like tests', 'cost and traces per agent'])],
         'keep': 'What does not change', 'chips': ['IaC', 'observability', 'security', 'code review', 'on-call'],
         'bubble': ['See you', 'in production'],
         'foot': 'As of December 2026 · questions?'},
  'cv': {'title': 'Who am I?',
         'sub': 'More than 25 years building platforms: infrastructure, cloud, DevOps and, now, AI',
         'name': 'Alejandro Escanero Blanco', 'role': 'Technology Architect Manager', 'org': 'Accenture · EMEA',
         'stats': [('25+', 'years in the field'), (None, 'certifications')],
         'langs_label': 'Languages', 'langs': ['Spanish', 'English'],
         'b_bg': 'Background',
         'bg': ['Technology architecture: I turn business needs into a platform architecture and guide how it is built.',
                'Infrastructure, cloud, DevOps and, now, generative AI and agent platforms, from analysis to development.'],
         'b_skills': 'Skills',
         'skills': ['Agent platforms', 'Infrastructure design and operations', 'DevOps processes', 'Software lifecycle management design', 'IaC and automation', 'Microservices',
                    'Kubernetes and cloud native', 'Go · Python', 'Multicloud: AWS · Azure · Google Cloud · Oracle', 'Observability'],
         'b_exp': 'Selected experience',
         'exp': [('AI platforms', 'Building agent platforms; multicloud, multitenant and security architecture; technical leadership.'),
                 ('Banking', 'Deployment model for the Appian operator across several OpenShift environments, and a software lifecycle assessment.'),
                 ('Telecommunications', 'DevOps architect: Hyperledger, Kafka, Tekton and Jenkins on OpenShift and Google Cloud; observability with Prometheus, Grafana and ELK.'),
                 ('Consulting', 'Cloud solution architect: end-to-end and DevOps solutions, on-premises and in the cloud, and managed services.'),
                 ('Public sector', 'Infrastructure and DevOps processes; private cloud with vCloud and OpenStack; IaC with GitLab CI and Ansible.')],
         'b_cert': 'Certifications',
         'certs': [('Kubernetes', ['CKS', 'CKA']),
                   ('Google Cloud', ['Professional Cloud Architect']),
                   ('AWS', ['Solutions Architect Professional', 'Solutions Architect Associate', 'Developer', 'SysOps Administrator', 'Well-Architected Proficient']),
                   ('Microsoft Azure', ['Administrator Associate', 'Data Fundamentals']),
                   ('Oracle Cloud', ['AI Architect'])]},
  'refs': {'title': 'References',
         'sub': 'The definitions in this talk, at their original source (checked in December 2026)',
         'groups': REFS_EN},
  'notes': [
    'Welcome. Twenty minutes, relaxed tone. The title plays on «Video Killed the Radio Star»: a new technology seems to kill the old one. Here the technology is the agent, which already writes the YAML, the pipelines and the IaC that made the DevOps Star famous. The new profiles (FDE, SDD, AI platform, evals) are the human answer to that change, not the killers. If someone says platform engineering already killed DevOps in 2022: it did not die then either.',
    'Who I am, in one minute: more than 25 years in systems, platforms, cloud and DevOps. Say where you look at the subject from: someone who has been, and still is, that DevOps Star.',
    "First, what the killer is. Anthropic, in «Building effective agents», tells the workflow, where code fixes the path, apart from the agent, where the LLM decides the next step and which tool to use. IBM says the same in other words: the agent designs its own workflow, and calling tools is not enough to be one. Below, how it works: the ReAct pattern, from a 2022 paper by Princeton and Google Research. The agent alternates reasoning (Thought), acting with a tool (Action) and observing the result (Observation), and repeats until it is solved. The example is a coding agent, like Claude Code: it reasons about where the bug is, runs the tests, reads the error and, once they pass, opens the PR.",
    "The four profiles almost everyone in the room knows, with their reference definition. DevOps, per IBM: combining and automating the work of development and operations. SRE, per Google's book: what happens when you ask a software engineer to design an operations team. Platform engineering, per IBM: the IDP is the platform team's product. Solutions architect, per Red Hat: understands the customer's problem and recommends the best solution. Ask the room how many recognise themselves in each card.",
    'Accelerationism. The word comes from 1990s philosophy and came back in 2022 in Silicon Valley as «e/acc»: speed technological change up instead of slowing it down. You do not need to buy the ideology to see the effect: the cycle of a change goes from months to hours. In the lifecycle, writing code stops being the expensive part and the bottleneck moves to specifying, reviewing and verifying. Google DORA 2025 measures it: AI raises throughput, but without good practices it raises instability too. In the company, smaller teams do more, and AI arrives before governance: in the 2026 IBM Institute for Business Value study, 77 % of technology leaders say adoption is outpacing their governance. That is why the classics cannot stand still: the DevOps engineer governs what the agent changes, the SRE measures with evals, the platform engineer serves agents and the solutions architect has to take the demo to production. That is what leads to the new profiles.',
    "The new profiles. FDE: Palantir called them «Deltas» in the early 2010s; a Dev builds one capability for many customers, a Delta uses many capabilities for one customer. OpenAI created its FDE team in early 2025 to close the gap between what models seem able to do and what customers really use; Anthropic has FDEs in its Applied AI team; and Accenture is training 30,000 people on Claude, its FDEs included, and runs FDE programmes with ServiceNow and Workday. SDD: the spec is the main artefact and agents implement it (GitHub's Spec Kit, AWS's Kiro). An eval, per Anthropic: a test for an AI system, with tasks, graders and outcomes. Remember: the names change fast, the artefact is what matters.",
    'The table says the same as the two previous slides, axis by axis. The bars are an opinion, not survey data: say so out loud. The message is the last band: choosing where to invest the next hour of learning.',
    'The life cycle does not disappear, it changes shape. Top, the classic one: each phase has a human owner and writing code is the expensive part. Bottom, with agents: the person brings intent, spec and review; the agent implements and verifies; and what fails goes back to the spec. The bottleneck becomes specifying well and reviewing well. IBM calls it the Agent Development Lifecycle; Anthropic recommends explore, plan, code and commit in Claude Code, with the plan kept apart from the execution.',
    'What happens to DevOps. It drops what the agent already does better or cheaper, keeps what makes things reliable, and starts on the new: the agent is just another tenant, with identity, permissions, evals and cost. It is the third mutation of the profile: automate, provide a platform, and now put guardrails on agents.',
    "The Platform Engineer is the classic profile that comes out best: the agent does not replace it, it is its new user. The idea is still self-service with guardrails, but now an agent walks the golden paths too, and it needs identity, sandboxes, a model gateway, cost per token and evals as a gate. Google's DORA 2025 report backs it: AI amplifies what is already there, and the quality of the internal platform decides what it returns.",
    "The agent takes tasks, not profiles. Each new profile inherits from a classic one. The Solutions Architect, who built the demo and the proposal, is replaced by the FDE, who takes it to production at the customer's site. The DevOps Star stops writing YAML by hand and writes the spec the agent turns into a pipeline. The Platform Engineer puts guardrails in place for agents too. The SRE's SLO becomes an eval that blocks a release. It is a mutation, not a murder.",
    'Three concrete actions for next week, and what does not change: infrastructure as code, observability, security, review and on-call. Questions.',
    "The source of each definition, by organisation, checked in December 2026. The links work in the HTML. Palantir's article is on its blog; its FDSE job posting says the same in one line.",
    'The licence: CC BY-NC 4.0, and the credit for the cover photo, «Steam Machine» by lopezlago, CC BY-SA 2.0. I made the robots with an image model.'],
 },
}

# ---------------------------------------------------------------- drawing primitives
o = []

def est(s, size, weight=400, font=FONT):
    k = 0.6 if font == MONO else (0.56 if weight >= 600 else 0.52)
    return len(s) * size * k

def fit(s, size, weight, maxw, where, font=FONT):
    if est(s, size, weight, font) > maxw:
        WARN.append(f'{where}: "{s}" ~{int(est(s, size, weight, font))}px > {int(maxw)}px')

def wrap(s, size, weight, maxw):
    lines, cur = [], ''
    for w in s.split():
        t = (cur + ' ' + w).strip()
        if est(t, size, weight) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    lines.append(cur)
    return lines

def rect(x, y, w, h, fill, stroke, rx=14, sw=2, dash=None, extra=''):
    d = f' stroke-dasharray="{dash}"' if dash else ''
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}{extra}/>')

def text(x, y, s, size=16, weight=400, fill=TXT, anchor='start', font=FONT, italic=False, ls=None):
    st = ' font-style="italic"' if italic else ''
    if ls: st += f' letter-spacing="{ls}"'
    o.append(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{st}>{e(s)}</text>')

def rich(x, y, parts, size, weight=800):
    spans = ''.join(f'<tspan fill="{pal[p[1]][1]}">{e(p[0])}</tspan>' if isinstance(p, tuple) else f'<tspan>{e(p)}</tspan>' for p in parts)
    o.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" fill="{TXT}">{spans}</text>')

def arrow(x1, y1, x2, y2, color='#9ca3af', w=3, mid='ah'):
    o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{w}" marker-end="url(#{mid})"/>')

def header(title, sub, key, where):
    text(60, 78, title, 44, 800)
    fit(title, 44, 800, 1800, where)
    text(60, 118, sub, 21, 400, SUB)
    fit(sub, 21, 400, 1800, where)
    o.append(f'<rect x="60" y="136" width="120" height="6" rx="3" fill="{pal[key][1]}"/>')

def footer(T, n):
    text(W - 60, H - 24, f"{T['deck']} · {n}/{TOTAL}", 15, 500, '#9ca3af', 'end', font=MONO)

SRC_WORD = ['Fuente']

def source_tag(x, y, label, maxw, where):
    """A small grey pill naming where a definition comes from."""
    s = f'{SRC_WORD[0]}: {label}'
    w = est(s, 14, 600) + 24
    rect(x, y, w, 30, '#f3f4f6', '#d1d5db', rx=15, sw=1)
    text(x + 12, y + 20, s, 14, 600, SUB)
    if w > maxw: WARN.append(f'{where}: source tag "{s}" ~{int(w)}px > {int(maxw)}px')

def card(x, y, w, h, key, num, name, purpose, labels, values, where, src='', desc=''):
    bg, fg = pal[key]
    rect(x, y, w, h, '#ffffff', fg, rx=14, sw=2.5)
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="58" rx="14" fill="{bg}"/>')
    o.append(f'<rect x="{x}" y="{y+44}" width="{w}" height="14" fill="{bg}"/>')
    o.append(f'<line x1="{x}" y1="{y+58}" x2="{x+w}" y2="{y+58}" stroke="{fg}" stroke-width="1.2"/>')
    o.append(f'<circle cx="{x+30}" cy="{y+29}" r="17" fill="{fg}"/>')
    text(x + 30, y + 36, str(num), 18, 700, '#ffffff', 'middle')
    text(x + 58, y + 38, name, 25, 800, fg)
    fit(name, 25, 800, w - 70, where)
    yy = y + 92
    if len(wrap(purpose, 20, 600, w - 40)) > 3: WARN.append(f'{where}: purpose wraps to more than 3 lines')
    for ln in wrap(purpose, 20, 600, w - 40)[:3]:
        text(x + 20, yy, ln, 20, 600, TXT); yy += 27
    yy = y + 92 + 3 * 27 + 8
    step = 78
    if desc:
        # two lines on what the role does day to day, between the definition and the fields
        dl = wrap(desc, 17, 400, w - 40)
        if len(dl) > 2: WARN.append(f'{where}: description wraps to {len(dl)} lines')
        for k, ln in enumerate(dl[:2]):
            text(x + 20, yy + 6 + k * 24, ln, 17, 400, SUB)
        yy += 6 + 2 * 24 + 14
        step = 66
    for lab, val in zip(labels, values):
        text(x + 20, yy, lab, 13, 700, fg, ls='1.2')
        text(x + 20, yy + 27, val, 19, 400 if not val.startswith('«') else 500, SUB, italic=val.startswith('«'))
        fit(val, 19, 400, w - 36, where)
        yy += step
    if src:
        source_tag(x + 20, y + h - 50, src, w - 40, where)

def bubble(x, y, w, lines, tx, ty, size=22):
    h = 26 + len(lines) * (size + 8)
    bx = min(max(tx - 18, x + 24), x + w - 60)
    o.append(f'<path d="M{bx},{y+h-2} L{tx},{ty} L{bx+36},{y+h-2} Z" fill="#ffffff" stroke="{pal["out"][1]}" stroke-width="2.5" stroke-linejoin="round"/>')
    rect(x, y, w, h, '#ffffff', pal['out'][1], rx=18, sw=2.5)
    o.append(f'<rect x="{bx+3}" y="{y+h-4}" width="30" height="6" fill="#ffffff"/>')
    for i, l in enumerate(lines):
        text(x + w / 2, y + 22 + size * 0.8 + i * (size + 8), l, size, 600, TXT, 'middle')
        fit(l, size, 600, w - 24, 'bubble')

def star_path(cx, cy, r, ri=None):
    import math
    ri = ri or r * 0.45
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else ri
        pts.append(f'{cx + rr*math.cos(a):.1f},{cy + rr*math.sin(a):.1f}')
    return 'M' + ' L'.join(pts) + ' Z'

# Tin-toy robots drawn by the author with an image model, in source/robots/<season>/<name>.webp.
# Every file is 864 px wide, cropped only at the top, with the feet resting 10 px above the bottom
# edge and the body centred at x = 425; that is what lets one box fit all of them.
SEASON = 'xmas'
ROBOT_ART = {
    ('retro', frozenset({'wrench', 'pager'}), 'happy'): 'classic-wrench-pager',
    ('retro', frozenset({'wrench'}), 'happy'): 'classic-wrench-pager',
    ('retro', frozenset({'key', 'badge'}), 'happy'): 'classic-key-badge',
    ('retro', frozenset({'clipboard'}), 'happy'): 'classic-clipboard',
    ('retro', frozenset({'headset', 'badge', 'clipboard'}), 'happy'): 'classic-headset-badge-clipboard',
    ('modern', frozenset({'clipboard', 'headset'}), 'happy'): 'modern-headset-clipboard',
    ('modern', frozenset({'laptop'}), 'happy'): 'modern-laptop',
    ('modern', frozenset({'headset'}), 'happy'): 'modern-headset',
    ('modern', frozenset({'wave'}), 'happy'): 'modern-wave',
    ('modern', frozenset(), 'wink'): 'modern-wink',
}
ART_W, ART_CX, ART_FEET = 864, 425, 10      # source width, body centre, feet above the bottom edge
ART_UNIT = 368 / 967 * 1.12                 # vector units per source pixel: antenna-to-feet, a little larger
MISSING_ROBOTS = set()
_art_cache = {}

def robot_image(name):
    """(data URI, width, height) of a robot as a 600 px tall lossy WebP, or None if it is not drawn yet."""
    if name in _art_cache: return _art_cache[name]
    import io
    from PIL import Image
    res = None
    for season in (SEASON, 'plain' if SEASON == 'xmas' else 'xmas'):
        path = os.path.join(HERE, 'source', 'robots', season, name + '.webp')
        if os.path.exists(path):
            im = Image.open(path).convert('RGBA')
            w, h = im.size
            small = im.resize((round(w * 600 / h), 600), Image.LANCZOS)
            buf = io.BytesIO(); small.save(buf, 'WEBP', quality=85, method=6)
            res = (b64(buf.getvalue(), 'image/webp'), w, h)
            break
    _art_cache[name] = res
    return res

def robot(cx, top, s, key, style='retro', mood='happy', acc=(), flip=False, face='left'):
    """A robot whose head top is at `top` and feet at `top + 316*s`.

    A tin-toy picture when one exists for (style, accessories, mood), facing `face`; otherwise the
    vector cartoon, about 220 x 330 units at scale 1, mirrored by `flip`."""
    name = ROBOT_ART.get((style, frozenset(acc), mood))
    art = robot_image(name) if name else None
    if art:
        uri, w, h = art
        k = ART_UNIT * s
        feet = top + 316 * s
        y = feet + ART_FEET * k - h * k
        tr = f'translate({cx},0) scale(-1,1) translate({-cx},0)' if face == 'right' else ''
        o.append(f'<image href="{uri}" x="{cx - ART_CX * k:.1f}" y="{y:.1f}" width="{w * k:.1f}" height="{h * k:.1f}"'
                 + (f' transform="{tr}"' if tr else '') + '/>')
        return
    MISSING_ROBOTS.add(name or f'{style}/{mood}/{"+".join(sorted(acc))}')
    bg, fg = pal[key]
    sx = -s if flip else s
    g = [f'<g transform="translate({cx},{top}) scale({sx},{s})" stroke="{INK}" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round">']
    def r(x, y, w, h, rx, fill, extra=''):
        g.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{extra}/>')
    def c(x, y, rr, fill):
        g.append(f'<circle cx="{x}" cy="{y}" r="{rr}" fill="{fill}"/>')
    def p(d, fill='none', sw=None):
        w_ = f' stroke-width="{sw}"' if sw else ''
        g.append(f'<path d="{d}" fill="{fill}"{w_}/>')
    wave = 'wave' in acc
    # legs and feet
    r(-55, 244, 36, 60, 10, bg); r(19, 244, 36, 60, 10, bg)
    r(-68, 296, 58, 20, 10, fg); r(10, 296, 58, 20, 10, fg)
    # left arm (viewer's left)
    r(-112, 126, 28, 98, 14, bg); c(-98, 232, 15, bg)
    # right arm, raised when waving
    if wave:
        g.append(f'<g transform="rotate(-140 90 140)">'); r(82, 126, 28, 98, 14, bg); c(96, 232, 15, bg); g.append('</g>')
    else:
        r(84, 126, 28, 98, 14, bg); c(98, 232, 15, bg)
    # body
    r(-82, 114, 164, 136, 20, bg)
    r(-48, 138, 96, 54, 9, '#ffffff')
    if style == 'retro':
        for i, col in enumerate(['#ef4444', '#facc15', '#22c55e']):
            c(-26 + i * 26, 165, 8, col)
    else:
        p('M-34,165 L-18,165 L-10,150 L2,180 L12,158 L18,165 L34,165', sw=3)
    r(-60, 206, 120, 12, 6, fg)
    if 'pager' in acc:
        r(26, 200, 34, 24, 4, '#374151'); r(31, 205, 24, 8, 2, '#a3e635')
    if 'badge' in acc:
        p(star_path(-52, 228, 14), '#facc15', 2.5)
    # neck and head
    r(-16, 98, 32, 18, 4, '#d1d5db')
    if style == 'retro':
        if 'hardhat' not in acc:
            g.append('<line x1="0" y1="0" x2="0" y2="-36"/>'); c(0, -42, 10, '#ef4444')
        r(-74, 0, 148, 100, 14, bg)
        r(-86, 34, 14, 30, 4, '#d1d5db'); r(72, 34, 14, 30, 4, '#d1d5db')
    else:
        if 'hardhat' not in acc and 'headset' not in acc:
            g.append('<line x1="-30" y1="4" x2="-44" y2="-22"/>'); c(-46, -26, 7, pal['out'][1])
        r(-74, 0, 148, 100, 48, bg)
    # face
    if style == 'retro':
        if mood == 'dizzy':
            for ex in (-30, 30):
                p(f'M{ex-11},{34} L{ex+11},{56} M{ex+11},{34} L{ex-11},{56}', sw=4.5)
        else:
            c(-30, 45, 14, '#ffffff'); c(30, 45, 14, '#ffffff'); c(-27, 47, 6, INK); c(33, 47, 6, INK)
        if mood == 'dizzy':
            p('M-26,82 Q-13,72 0,82 T26,82', sw=3.5)
        else:
            r(-26, 74, 52, 12, 4, '#ffffff')
            g.append('<line x1="-13" y1="74" x2="-13" y2="86" stroke-width="2"/><line x1="0" y1="74" x2="0" y2="86" stroke-width="2"/><line x1="13" y1="74" x2="13" y2="86" stroke-width="2"/>')
    else:
        r(-54, 28, 108, 34, 17, INK)
        g.append(f'<ellipse cx="-24" cy="45" rx="11" ry="{4 if mood == "wink" else 8}" fill="#67e8f9" stroke="none"/>')
        g.append('<ellipse cx="24" cy="45" rx="11" ry="8" fill="#67e8f9" stroke="none"/>')
        p('M-22,76 Q0,92 22,76', sw=4)
    # accessories
    if 'hardhat' in acc:
        p('M-70,10 Q-72,-48 0,-50 Q72,-48 70,10 Z', '#facc15')
        r(-92, 2, 184, 14, 7, '#eab308')
        g.append('<line x1="0" y1="-48" x2="0" y2="6" stroke-width="2.5"/>')
    if 'headset' in acc:
        p('M-80,40 Q-80,-40 0,-40 Q80,-40 80,40', sw=6)
        r(-92, 26, 20, 40, 8, fg); r(72, 26, 20, 40, 8, fg)
        p('M-82,62 Q-80,92 -40,92', sw=3); c(-36, 92, 6, INK)
    if 'radio' in acc:
        r(-170, 210, 96, 62, 10, '#fdba74')
        c(-146, 241, 18, '#ffffff'); c(-146, 241, 7, INK)
        r(-120, 222, 36, 10, 3, '#ffffff'); r(-120, 240, 36, 6, 3, INK); r(-120, 254, 36, 6, 3, INK)
        g.append('<line x1="-160" y1="210" x2="-186" y2="168"/>'); c(-188, 164, 5, INK)
    if 'briefcase' in acc:
        p('M106,236 L106,226 Q106,218 116,218 L140,218 Q150,218 150,226 L150,236', sw=4)
        r(88, 234, 82, 58, 8, '#92400e'); g.append('<line x1="88" y1="256" x2="170" y2="256" stroke-width="2.5"/>')
        r(121, 250, 14, 12, 2, '#facc15')
    if 'clipboard' in acc:
        r(96, 168, 70, 92, 8, '#ffffff'); r(116, 160, 30, 14, 4, '#9ca3af')
        for i in range(4):
            g.append(f'<line x1="108" y1="{192+i*16}" x2="{154 - (i%2)*14}" y2="{192+i*16}" stroke-width="2.5" stroke="{fg}"/>')
    if 'wrench' in acc:
        p('M98,232 L150,180', sw=10)
        p('M140,168 a16,16 0 1 0 22,22 l-10,-2 l-4,-8 l-2,-10 z', '#9ca3af', 3)
    if 'key' in acc:
        c(150, 214, 16, '#facc15'); c(150, 214, 6, '#ffffff')
        p('M112,232 L138,222', sw=7)
    if 'laptop' in acc:
        r(-176, 196, 92, 58, 6, '#374151'); r(-170, 202, 80, 44, 3, '#67e8f9')
        r(-186, 252, 112, 10, 4, '#9ca3af')
    g.append('</g>')
    o.extend(g)

def svg_open(n, label):
    o.clear()
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{e(label)}">')
    o.append(f'<defs><marker id="ah{n}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#9ca3af"/></marker>'
             f'<filter id="sh{n}" x="-5%" y="-5%" width="110%" height="115%"><feDropShadow dx="0" dy="3" stdDeviation="6" flood-color="#111827" flood-opacity="0.08"/></filter></defs>')
    o.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')

# ---------------------------------------------------------------- slides
SRC = os.path.join(HERE, 'source')

def b64(path_or_bytes, mime):
    import base64
    data = path_or_bytes if isinstance(path_or_bytes, bytes) else open(path_or_bytes, 'rb').read()
    return f'data:{mime};base64,' + base64.b64encode(data).decode()

def cover_photo():
    # The source photo is a 1.1 MB PNG; a JPEG keeps the pages light and looks the same.
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.open(os.path.join(SRC, 'cover-background.png')).convert('RGB').save(buf, 'JPEG', quality=88)
    return b64(buf.getvalue(), 'image/jpeg')

def slide_cover(T):
    """The cover of the source deck (photo, dark top gradient, grey Open Sans title, blue rules), with this talk's title."""
    S = T['s1']
    o.clear()
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{e(T["deck"])}">')
    font = b64(os.path.join(SRC, 'open-sans-latin-700-normal.woff2'), 'font/woff2')
    o.append(f"<defs><style>@font-face{{font-family:'Open Sans Cover';font-weight:700;src:url({font}) format('woff2')}}</style>"
             '<linearGradient id="cg" x1="0" y1="0" x2="0" y2="1">'
             '<stop offset="0" stop-color="#1c1c1c"/><stop offset="0.8" stop-color="#1c1c1c" stop-opacity="0"/></linearGradient>'
             '<linearGradient id="cr" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#2f6aa8"/><stop offset="1" stop-color="#7b9fc9"/></linearGradient></defs>')
    o.append(f'<image href="{cover_photo()}" x="0" y="0" width="{W}" height="{H}" preserveAspectRatio="none"/>')
    o.append(f'<rect x="0" y="0" width="{W}" height="538" fill="url(#cg)"/>')
    cf = "'Open Sans Cover','Open Sans',Arial,sans-serif"
    for k, ln in enumerate(S['title']):
        o.append(f'<text x="{W/2}" y="{108 + k*120}" font-family="{cf}" font-size="96" font-weight="700" fill="#cccccc" text-anchor="middle">{e(ln)}</text>')
        fit(ln, 96, 700, 1800, 'cover title')
    o.append(f'<rect x="426" y="244" width="964" height="5" rx="2" fill="url(#cr)"/>')
    o.append(f'<text x="{W/2}" y="318" font-family="{cf}" font-size="34" font-weight="700" fill="#cccccc" text-anchor="middle">{e(S["sub"])}</text>')
    o.append(f'<line x1="82" y1="1010" x2="{82+1756}" y2="1010" stroke="#7b9fc9" stroke-width="1.5"/>')
    o.append('</svg>'); return '\n'.join(o)

def render_imported(T):
    """The licence slide from source/imported.pptx, as a 1920x1080 SVG wrapping a 3840x2160 render.

    The date is this talk's; the English deck gets the licence slide translated. LibreOffice
    renders it, so Open Sans must be installed or the slide silently changes font."""
    import shutil, glob
    from pptx import Presentation
    if 'Open Sans' not in subprocess.run(['fc-list', ':', 'family'], capture_output=True, text=True).stdout:
        sys.exit('Open Sans is not installed (apt-get install fonts-open-sans): the licence slide would render in another font')
    I = T['imported']
    tmp = tempfile.mkdtemp()
    deck = os.path.join(tmp, 'imported.pptx')
    prs = Presentation(os.path.join(SRC, 'imported.pptx'))
    # The CV (slide 1) is drawn by slide_cv now; only the licence slide is rendered from here.
    ids = prs.slides._sldIdLst
    ids.remove(ids[0])
    changed = 0
    for sl in prs.slides:
        for sh in sl.shapes:
            if not sh.has_text_frame: continue
            for para in sh.text_frame.paragraphs:
                for r in para.runs:
                    t = r.text
                    if '19/11/2025' in t:
                        t = t.replace('19/11/2025', I['date']); changed += 1
                    t = I['tr'].get(t, t)
                    if t != r.text: r.text = t
    if changed < 1: sys.exit(f'imported licence slide: expected the date in its footer, replaced {changed}')
    prs.save(deck)
    subprocess.run(['soffice', '--headless', '--convert-to', 'pdf', '--outdir', tmp, deck], check=True, capture_output=True)
    subprocess.run(['pdftoppm', '-r', '288', '-png', os.path.join(tmp, 'imported.pdf'), os.path.join(tmp, 'p')], check=True)
    pngs = sorted(glob.glob(os.path.join(tmp, 'p-*.png')))
    if len(pngs) != 1: sys.exit(f'imported licence slide: rendered {len(pngs)} pages, expected 1')
    label = T['imported']['tr'].get('Información de Licencia', 'Información de Licencia')
    out = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{e(label)}">'
           f'<image href="{b64(pngs[0], "image/png")}" x="0" y="0" width="{W}" height="{H}"/></svg>')
    shutil.rmtree(tmp, ignore_errors=True)
    return out

def block(x, y, w, h, key, num, title, n, where):
    """A card with a coloured header band and a numbered circle, as in the proposal diagrams."""
    bg, fg = pal[key]
    o.append(f'<g filter="url(#sh{n})">'); rect(x, y, w, h, '#ffffff', fg, rx=16, sw=2.5); o.append('</g>')
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="58" rx="16" fill="{bg}"/><rect x="{x}" y="{y+44}" width="{w}" height="14" fill="{bg}"/>')
    o.append(f'<line x1="{x}" y1="{y+58}" x2="{x+w}" y2="{y+58}" stroke="{fg}" stroke-width="1.2"/>')
    o.append(f'<circle cx="{x+34}" cy="{y+29}" r="17" fill="{fg}"/>')
    text(x + 34, y + 36, str(num), 18, 700, '#ffffff', 'middle')
    text(x + 64, y + 38, title, 25, 800, fg); fit(title, 25, 800, w - 80, where)

def chips(x, y, maxw, items, key, size, where, h=38, gap=10, fill='#ffffff', pack=False):
    """Pills laid out left to right, wrapping; returns the y below the last row.

    pack=True puts each pill in the first row it fits (first fit), so a long pill does not
    leave a short row behind it; the order then changes, which suits an unordered list."""
    bg, fg = pal[key]
    rows = []   # [row y, next x]
    for it in items:
        w = est(it, size, 600) * 0.97 + 26   # est runs wide on lowercase; centred text absorbs the rest
        if w > maxw: WARN.append(f'{where}: chip "{it}" ~{int(w)}px > {int(maxw)}px')
        row = next((r for r in rows if r[1] + w <= x + maxw), None) if pack else \
              (rows[-1] if rows and rows[-1][1] + w <= x + maxw else None)
        if row is None:
            row = [y + len(rows) * (h + gap), x]; rows.append(row)
        rect(row[1], row[0], w, h, fill if fill != 'band' else bg, fg, rx=h / 2, sw=1.5)
        text(row[1] + w / 2, row[0] + h / 2 + size * 0.36, it, size, 600, TXT, 'middle')
        row[1] += w + gap
    return (rows[-1][0] if rows else y - gap - h) + h

def slide_cv(T, n):
    """The author's CV, drawn in the block style of the rest of the deck, with the author's illustration."""
    S = T['cv']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'out', 'cv')
    y0, y1 = 176, 1004
    # left: the illustration, name, role and two figures
    lx, lw = 60, 500
    bg, fg = pal['out']
    o.append(f'<g filter="url(#sh{n})">'); rect(lx, y0, lw, y1 - y0, bg, fg, rx=20, sw=2.5); o.append('</g>')
    px, py, ps = lx + 30, y0 + 30, lw - 60
    o.append(f'<clipPath id="cvp{n}"><rect x="{px}" y="{py}" width="{ps}" height="{ps}" rx="14"/></clipPath>')
    o.append(f'<image href="{b64(os.path.join(SRC, "author-desk.jpg"), "image/jpeg")}" x="{px}" y="{py}" width="{ps}" height="{ps}" '
             f'preserveAspectRatio="xMidYMid slice" clip-path="url(#cvp{n})"/>')
    rect(px, py, ps, ps, 'none', fg, rx=14, sw=2)
    ty = py + ps + 52
    text(lx + 30, ty, S['name'], 30, 800, TXT); fit(S['name'], 30, 800, lw - 60, 'cv name')
    text(lx + 30, ty + 36, S['role'], 22, 700, fg); fit(S['role'], 22, 700, lw - 60, 'cv role')
    text(lx + 30, ty + 68, S['org'], 20, 500, SUB)
    sy, sw_ = ty + 100, (lw - 60 - 16) / 2
    for i, (num, lab) in enumerate(S['stats']):
        num = num or str(sum(len(c) for _, c in S['certs']))   # counted, never typed
        sx = lx + 30 + i * (sw_ + 16)
        rect(sx, sy, sw_, 88, '#ffffff', fg, rx=12, sw=1.5)
        text(sx + 18, sy + 46, num, 36, 800, fg, font=MONO)
        text(sx + 18, sy + 74, lab, 17, 600, SUB); fit(lab, 17, 600, sw_ - 30, 'cv stat')
    ly = sy + 88 + 56
    text(lx + 30, ly, S['langs_label'].upper(), 13, 700, fg, ls='1.2')
    text(lx + 30 + est(S['langs_label'].upper(), 13, 700) + 1.6 * len(S['langs_label']) + 26, ly, ' · '.join(S['langs']), 19, 600, TXT)
    if ly + 12 > y1: WARN.append(f'cv: left column overflows by {int(ly + 12 - y1)}px')
    # right: four blocks
    rx0, gap = lx + lw + 26, 24
    rw = 1860 - rx0
    w1 = (rw - gap) * 0.43; w2 = rw - gap - w1
    h1 = 288
    # 1 background
    block(rx0, y0, w1, h1, 'plat', 1, S['b_bg'], n, 'cv bg')
    yy = y0 + 96
    for k, para in enumerate(S['bg']):
        for ln in wrap(para, 20, 500 if k else 600, w1 - 52):
            text(rx0 + 26, yy, ln, 20, 500 if k else 600, TXT if not k else SUB); yy += 28
        yy += 10
    if yy - 28 > y0 + h1 - 16: WARN.append(f'cv background: overflows by {int(yy - 28 - (y0 + h1 - 16))}px')
    # 2 skills
    x2 = rx0 + w1 + gap
    block(x2, y0, w2, h1, 'app', 2, S['b_skills'], n, 'cv skills')
    end = chips(x2 + 24, y0 + 80, w2 - 48, S['skills'], 'app', 16, 'cv skills', h=32, gap=8, pack=True)
    if end > y0 + h1 - 14: WARN.append(f'cv skills: overflows by {int(end - (y0 + h1 - 14))}px')
    # 3 experience
    y2 = y0 + h1 + gap; h2 = y1 - y2
    w3 = rw * 0.56; w4 = rw - gap - w3
    block(rx0, y2, w3, h2, 'ops', 3, S['b_exp'], n, 'cv exp')
    yy = y2 + 88
    for sector, what in S['exp']:
        text(rx0 + 26, yy, sector.upper(), 13, 800, pal['ops'][1], ls='1.2')
        lines = wrap(what, 18, 500, w3 - 52)
        if len(lines) > 2: WARN.append(f'cv exp {sector}: {len(lines)} lines')
        for k, ln in enumerate(lines):
            text(rx0 + 26, yy + 25 + k * 24, ln, 18, 500, SUB)
        yy += 25 + len(lines) * 24 + 12
    if yy - 12 > y1 - 14: WARN.append(f'cv exp: overflows by {int(yy - 12 - (y1 - 14))}px')
    # 4 certifications
    x4 = rx0 + w3 + gap
    block(x4, y2, w4, h2, 'prot', 4, S['b_cert'], n, 'cv certs')
    yy = y2 + 94
    for vendor, names in S['certs']:
        text(x4 + 24, yy, vendor.upper(), 13, 800, pal['prot'][1], ls='1.2')
        yy = chips(x4 + 24, yy + 12, w4 - 48, names, 'prot', 15, 'cv certs', h=30, gap=8, fill='band') + 26
    if yy - 26 > y1 - 14: WARN.append(f'cv certs: overflows by {int(yy - 26 - (y1 - 14))}px')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def profiles(T, key, n, robot_args, sk):
    S = T[sk]; svg_open(n, S['title'])
    header(S['title'], S['sub'], key, sk)
    x0, y0, w, h, gap = 60, 176, 352, 560, 22
    for i, (name, purpose, vals, src, *desc) in enumerate(S['cards']):
        card(x0 + i * (w + gap), y0, w, h, key, i + 1, name, purpose, S['labels'], vals, f's{n} card {i+1}', src, *desc)
    # robot area
    rect(1556, y0, 304, h, pal[key][0], pal[key][0], rx=20, sw=0)
    robot(1708, y0 + 266, 0.74, key, *robot_args)
    bubble(1578, y0 + 22, 260, S['bubble'], 1700, y0 + 250, 21)
    # timeline
    ty = 830
    text(60, ty - 22, S['tl_title'], 20, 700, TXT)
    o.append(f'<line x1="60" y1="{ty+40}" x2="1860" y2="{ty+40}" stroke="{pal[key][1]}" stroke-width="3" opacity="0.35"/>')
    sx = 60; step = 1800 / len(S['tl'])
    for i, (yr, what) in enumerate(S['tl']):
        x = sx + i * step + 30
        o.append(f'<circle cx="{x}" cy="{ty+40}" r="11" fill="#ffffff" stroke="{pal[key][1]}" stroke-width="4"/>')
        o.append(f'<rect x="{x+20}" y="{ty+22}" width="{est(yr, 24, 800, MONO)+16}" height="36" fill="#ffffff"/>')
        text(x + 28, ty + 49, yr, 24, 800, pal[key][1], font=MONO)
        text(x, ty + 100, what, 21, 400, SUB)
        fit(what, 21, 400, min(step - 20, 1860 - x), f's{n} timeline')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide4(T, n):
    S = T['s4']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'ops', 's4')
    x0, y0 = 60, 176
    cw = [250, 395, 395]; rh = 82
    heads = [(S['h_axis'], 'plat'), (S['h_old'], OLD), (S['h_new'], NEW)]
    x = x0
    for (hd, k), w in zip(heads, cw):
        rect(x, y0, w - 8, 52, pal[k][0], pal[k][1], rx=10, sw=2)
        text(x + 18, y0 + 34, hd, 21, 800, pal[k][1]); x += w
    for i, (ax, a, b) in enumerate(S['rows']):
        y = y0 + 64 + i * rh
        if i % 2 == 0:
            rect(x0, y, sum(cw) - 8, rh - 6, '#f9fafb', '#f9fafb', rx=8, sw=0)
        text(x0 + 18, y + 46, ax, 20, 700, TXT); fit(ax, 20, 700, cw[0] - 24, 's4 axis')
        text(x0 + cw[0] + 18, y + 46, a, 20, 400, SUB); fit(a, 20, 400, cw[1] - 30, 's4 old')
        text(x0 + cw[0] + cw[1] + 18, y + 46, b, 20, 500, TXT); fit(b, 20, 500, cw[2] - 30, 's4 new')
    # chart
    cx0, cy0, cwid, chei = 1130, 176, 730, 562
    rect(cx0, cy0, cwid, chei, '#ffffff', '#e5e7eb', rx=16, sw=1.5)
    text(cx0 + 28, cy0 + 44, S['chart'], 22, 700, TXT)
    lx = cx0 + 28
    for lab, k in ((S['h_old'], OLD), (S['h_new'], NEW)):
        rect(lx, cy0 + 64, 18, 18, pal[k][1], pal[k][1], rx=4, sw=0)
        text(lx + 28, cy0 + 79, lab, 18, 500, SUB); lx += est(lab, 18) + 70
    bx = cx0 + 230; bw = 440; unit = bw / 5
    gy0 = cy0 + 108; gy1 = cy0 + chei - 58
    for v in range(0, 6):
        gx = bx + v * unit
        o.append(f'<line x1="{gx}" y1="{gy0}" x2="{gx}" y2="{gy1}" stroke="#e5e7eb" stroke-width="1"/>')
        text(gx, gy1 + 24, str(v), 15, 400, '#9ca3af', 'middle')
    step = (gy1 - gy0) / len(S['skills'])
    for i, sk in enumerate(S['skills']):
        y = gy0 + i * step + 12
        text(bx - 16, y + 30, sk, 19, 500, TXT, 'end'); fit(sk, 19, 500, 200, 's4 skill')
        for j, (vals, k, lab) in enumerate(((S['v_old'], OLD, S['h_old']), (S['v_new'], NEW, S['h_new']))):
            v = vals[i]; yy = y + j * 22
            o.append(f'<rect x="{bx}" y="{yy}" width="{v*unit}" height="20" rx="4" fill="{pal[k][1]}"><title>{e(sk)} · {e(lab)}: {v}</title></rect>')
            text(bx + v * unit + 8, yy + 16, str(v), 15, 600, SUB)
    text(cx0 + cwid - 24, cy0 + chei - 12, S['note'], 15, 400, '#9ca3af', 'end', italic=True)
    # band
    rect(60, 780, 1800, 180, pal['ops'][0], pal['ops'][1], rx=20, sw=2)
    robot(200, 822, 0.39, 'ops', 'modern', 'wink', (), face='right')
    text(340, 856, S['band'][0], 30, 700, TXT); text(340, 904, S['band'][1], 30, 700, pal['ops'][1])
    fit(S['band'][1], 30, 700, 1480, 's4 band')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide5(T, n):
    S = T['s5']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'app', 's5')
    y0 = 176
    text(60, y0 + 20, S['h_old'], 18, 700, pal[OLD][1], ls='1')
    text(470 + 260, y0 + 20, S['h_mid'], 18, 700, SUB, 'middle', ls='0.5')
    text(1010, y0 + 20, S['h_new'], 18, 700, pal[NEW][1], ls='1')
    ch, gap = 118, 22
    for i, (a, inh, becomes, b) in enumerate(S['pairs']):
        y = y0 + 40 + i * (ch + gap)
        for (xx, ww, k, nm) in ((60, 380, OLD, a), (1010, 420, NEW, b)):
            bg, fg = pal[k]
            rect(xx, y, ww, ch, bg, fg, rx=14, sw=2.5)
            o.append(f'<circle cx="{xx+36}" cy="{y+ch/2}" r="18" fill="{fg}"/>')
            text(xx + 36, y + ch / 2 + 7, str(i + 1), 18, 700, '#ffffff', 'middle')
            text(xx + 68, y + ch / 2 + 9, nm, 26, 800, fg); fit(nm, 26, 800, ww - 80, 's5 name')
        # middle: inherited → becomes
        mx = 470
        rect(mx, y + 22, 520, ch - 44, '#ffffff', '#d1d5db', rx=37, sw=1.5)
        text(mx + 24, y + ch / 2 + 8, inh, 19, 500, pal[OLD][1], italic=inh.startswith('«'))
        text(mx + 496, y + ch / 2 + 8, becomes, 19, 700, pal[NEW][1], 'end')
        fit(inh + '   ' + becomes, 19, 600, 440, 's5 mid')
        arrow(440, y + ch / 2, 466, y + ch / 2, mid=f'ah{n}')
        arrow(990, y + ch / 2, 1006, y + ch / 2, mid=f'ah{n}')
    # robots handing over the keys
    rx0 = 1460
    rect(rx0, y0 + 40, 400, 4 * ch + 3 * gap, pal['app'][0], pal['app'][0], rx=20, sw=0)
    robot(rx0 + 110, y0 + 290, 0.7, OLD, 'retro', 'happy', ('key', 'badge'), face='right')
    robot(rx0 + 305, y0 + 300, 0.66, NEW, 'modern', 'happy', ('headset',), flip=True)
    bubble(rx0 + 24, y0 + 64, 300, S['bubble'], rx0 + 110, y0 + 270, 21)
    # band
    rect(60, 780, 1800, 160, '#ffffff', pal['app'][1], rx=20, sw=3)
    o.append(f'<path d="{star_path(130, 860, 34)}" fill="#facc15" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>')
    text(190, 846, S['band'][0], 36, 800, pal['app'][1])
    text(190, 896, S['band'][1], 26, 500, TXT); fit(S['band'][1], 26, 500, 1640, 's5 band')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide6(T, n):
    S = T['s6']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'ops', 's6')
    x0, y0, w, h, gap = 60, 180, 445, 470, 25
    for i, (name, bullets) in enumerate(S['cards']):
        x = x0 + i * (w + gap)
        bg, fg = pal['ops']
        o.append(f'<g filter="url(#sh{n})">'); rect(x, y0, w, h, '#ffffff', fg, rx=16, sw=2.5); o.append('</g>')
        o.append(f'<rect x="{x}" y="{y0}" width="{w}" height="120" rx="16" fill="{bg}"/><rect x="{x}" y="{y0+100}" width="{w}" height="20" fill="{bg}"/>')
        o.append(f'<line x1="{x}" y1="{y0+120}" x2="{x+w}" y2="{y0+120}" stroke="{fg}" stroke-width="1.2"/>')
        o.append(f'<circle cx="{x+44}" cy="{y0+60}" r="26" fill="{fg}"/>')
        text(x + 44, y0 + 70, str(i + 1), 26, 800, '#ffffff', 'middle')
        for j, ln in enumerate(wrap(name, 27, 800, w - 110)[:2]):
            text(x + 86, y0 + 54 + j * 34 + (17 if len(wrap(name, 27, 800, w - 110)) == 1 else 0), ln, 27, 800, fg)
        yy = y0 + 180
        for b in bullets:
            o.append(f'<path d="M{x+30},{yy-14} l8,8 l14,-16" fill="none" stroke="{pal["app"][1]}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
            for k, ln in enumerate(wrap(b, 22, 400, w - 90)[:2]):
                text(x + 66, yy + k * 30, ln, 22, 400, TXT)
            yy += 30 * len(wrap(b, 22, 400, w - 90)[:2]) + 48
    # robot
    rect(1495, y0, 365, h + 110, pal['out'][0], pal['out'][0], rx=20, sw=0)
    robot(1680, y0 + 220, 0.92, NEW, 'modern', 'happy', ('wave',))
    bubble(1530, y0 + 26, 290, S['bubble'], 1640, y0 + 210, 24)
    # what does not change
    ky = 700
    text(60, ky + 38, S['keep'], 22, 700, pal['app'][1])
    x = 60 + est(S['keep'], 22, 700) + 30
    for ch in S['chips']:
        wch = est(ch, 20, 600) + 44
        rect(x, ky + 4, wch, 52, pal['app'][0], pal['app'][1], rx=26, sw=2)
        text(x + wch / 2, ky + 38, ch, 20, 600, TXT, 'middle'); x += wch + 14
    if x > 1480: WARN.append(f's6 chips overflow to {int(x)}')
    rect(0, 900, W, 180, '#f9fafb', '#f9fafb', rx=0, sw=0)
    o.append(f'<line x1="0" y1="900" x2="{W}" y2="900" stroke="#e5e7eb" stroke-width="2"/>')
    text(W / 2, 1000, S['foot'], 40, 800, TXT, 'middle')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def stage(x, y, w, h, key, name, art, who, where):
    bg, fg = pal[key]
    rect(x, y, w, h, '#ffffff', fg, rx=12, sw=2)
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="44" rx="12" fill="{bg}"/><rect x="{x}" y="{y+32}" width="{w}" height="12" fill="{bg}"/>')
    o.append(f'<line x1="{x}" y1="{y+44}" x2="{x+w}" y2="{y+44}" stroke="{fg}" stroke-width="1"/>')
    text(x + 14, y + 30, name, 20, 800, fg); fit(name, 20, 800, w - 20, where)
    text(x + 14, y + 76, art, 17, 500, TXT); fit(art, 17, 500, w - 20, where)
    text(x + 14, y + 104, who, 16, 400, SUB, italic=True); fit(who, 16, 400, w - 20, where)

def slide_sdlc(T, n):
    S = T['sdlc']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'out', 'sdlc')
    lx, sx = 60, 250; sw_, gap, sh = 200, 25, 124
    for row, (lab, stages, key) in enumerate(((S['lane_old'], S['old'], OLD), (S['lane_new'], S['new'], NEW))):
        y = 186 + row * 196
        bg, fg = pal[key]
        rect(lx, y - 14, 1800, sh + 28, bg, bg, rx=18, sw=0)
        text(lx + 20, y + sh / 2 + 8, lab, 22, 800, fg); fit(lab, 22, 800, sx - lx - 30, 'sdlc lane')
        for i, (nm, art, who) in enumerate(stages):
            x = sx + i * (sw_ + gap)
            stage(x, y, sw_, sh, key, nm, art, who, 'sdlc stage')
            if i < len(stages) - 1:
                cx = x + sw_ + gap / 2; cy = y + sh / 2
                o.append(f'<path d="M{cx-5},{cy-11} L{cx+5},{cy} L{cx-5},{cy+11}" fill="none" stroke="{fg}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
    # feedback loop under the agentic lane: from Observe/Verify back to Spec
    y2 = 186 + 196 + sh
    x_spec = sx + 1 * (sw_ + gap) + sw_ / 2
    x_last = sx + 6 * (sw_ + gap) + sw_ / 2
    o.append(f'<path d="M{x_last},{y2+2} L{x_last},{y2+48} L{x_spec},{y2+48} L{x_spec},{y2+8}" fill="none" stroke="{pal[NEW][1]}" stroke-width="3" stroke-dasharray="8 6" marker-end="url(#ah{n})"/>')
    o.append(f'<rect x="{(x_spec+x_last)/2 - est(S["loop"], 18, 600)/2 - 14}" y="{y2+32}" width="{est(S["loop"], 18, 600)+28}" height="32" rx="16" fill="#ffffff"/>')
    text((x_spec + x_last) / 2, y2 + 54, S['loop'], 18, 600, pal[NEW][1], 'middle')
    source_tag(60, y2 + 76, S['src'], 1800, 'sdlc source')
    # insights
    iy = 660; iw = 470; igap = 25
    for i, (t, d) in enumerate(S['insights']):
        x = 60 + i * (iw + igap)
        bg, fg = pal['out']
        o.append(f'<g filter="url(#sh{n})">'); rect(x, iy, iw, 210, '#ffffff', fg, rx=16, sw=2); o.append('</g>')
        o.append(f'<circle cx="{x+36}" cy="{iy+46}" r="18" fill="{fg}"/>')
        text(x + 36, iy + 53, str(i + 1), 18, 700, '#ffffff', 'middle')
        text(x + 66, iy + 54, t, 23, 800, fg); fit(t, 23, 800, iw - 80, 'sdlc insight')
        for k, ln in enumerate(wrap(d, 23, 400, iw - 50)[:2]):
            text(x + 26, iy + 112 + k * 34, ln, 23, 400, TXT)
    rect(1545, iy, 315, 260, pal['out'][0], pal['out'][0], rx=20, sw=0)
    robot(1630, iy + 87, 0.51, OLD, 'retro', 'happy', ('clipboard',), face='right')
    robot(1780, iy + 87, 0.51, NEW, 'modern', 'happy', ('laptop',), flip=True)
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide_devops(T, n):
    S = T['devops']; svg_open(n, S['title'])
    header(S['title'], S['sub'], OLD, 'devops')
    x0, y0, w, h, gap = 60, 180, 445, 430, 25
    for i, (name, key, bullets) in enumerate(S['cols']):
        x = x0 + i * (w + gap)
        bg, fg = pal[key]
        o.append(f'<g filter="url(#sh{n})">'); rect(x, y0, w, h, '#ffffff', fg, rx=16, sw=2.5); o.append('</g>')
        o.append(f'<rect x="{x}" y="{y0}" width="{w}" height="70" rx="16" fill="{bg}"/><rect x="{x}" y="{y0+54}" width="{w}" height="16" fill="{bg}"/>')
        o.append(f'<line x1="{x}" y1="{y0+70}" x2="{x+w}" y2="{y0+70}" stroke="{fg}" stroke-width="1.2"/>')
        icon = {0: f'M{x+26},{y0+24} l22,22 M{x+48},{y0+24} l-22,22', 1: f'M{x+22},{y0+36} l10,10 l18,-20', 2: f'M{x+37},{y0+22} l0,28 M{x+23},{y0+36} l28,0'}[i]
        o.append(f'<circle cx="{x+37}" cy="{y0+35}" r="21" fill="{fg}"/><path d="{icon}" fill="none" stroke="#ffffff" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/>')
        text(x + 72, y0 + 45, name, 27, 800, fg); fit(name, 27, 800, w - 90, 'devops col')
        yy = y0 + 118
        for b in bullets:
            o.append(f'<circle cx="{x+30}" cy="{yy-7}" r="5" fill="{fg}"/>')
            lines = wrap(b, 21, 400, w - 70)[:2]
            for k, ln in enumerate(lines):
                text(x + 48, yy + k * 28, ln, 21, 400, TXT)
            yy += 28 * len(lines) + 34
        if i == 2:
            source_tag(x + 24, y0 + h - 48, S['src_col'], w - 48, 'devops source')
    # robot: the DevOps Star, mutated
    rect(1495, y0, 365, h, pal[OLD][0], pal[OLD][0], rx=20, sw=0)
    robot(1680, y0 + 200, 0.64, OLD, 'retro', 'happy', ('headset', 'badge', 'clipboard'))
    bubble(1520, y0 + 18, 315, S['bubble'], 1650, y0 + 168, 22)
    # chain of mutations
    cy = 650
    text(60, cy + 24, S['chain_title'], 22, 700, TXT)
    cw = 560; cg = 60
    keys = ('plat', 'app', NEW)
    for i, (yr, nm, d) in enumerate(S['chain']):
        x = 60 + i * (cw + cg)
        bg, fg = pal[keys[i]]
        rect(x, cy + 48, cw, 150, bg, fg, rx=16, sw=2)
        text(x + 24, cy + 96, yr, 22, 800, fg, font=MONO)
        text(x + 24 + est(yr, 22, 800, MONO) + 16, cy + 96, nm, 26, 800, TXT); fit(nm, 26, 800, cw - 120, 'devops chain')
        text(x + 24, cy + 140, d, 21, 400, SUB); fit(d, 21, 400, cw - 40, 'devops chain')
        if i == 2:
            source_tag(x + 24, cy + 158, S['src_chain'], cw - 48, 'devops chain source')
        if i < 2:
            arrow(x + cw + 8, cy + 123, x + cw + cg - 8, cy + 123, color='#9ca3af', w=4, mid=f'ah{n}')
    o.append(f'<path d="{star_path(96, 950, 30)}" fill="#facc15" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>')
    text(146, 962, S['motto'], 32, 800, pal[OLD][1]); fit(S['motto'], 32, 800, 1700, 'devops motto')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide_platform(T, n):
    S = T['platform']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'plat', 'platform')
    x0, y0 = 60, 180
    cw = [240, 470, 690]; rh = 96
    heads = [(S['h_axis'], 'plat'), (S['h_old'], OLD), (S['h_new'], NEW)]
    x = x0
    for (hd, k), w in zip(heads, cw):
        rect(x, y0, w - 8, 56, pal[k][0], pal[k][1], rx=10, sw=2)
        text(x + 18, y0 + 37, hd, 22, 800, pal[k][1]); x += w
    for i, (ax, a, b) in enumerate(S['rows']):
        y = y0 + 70 + i * rh
        if i % 2 == 0:
            rect(x0, y, sum(cw) - 8, rh - 8, '#f9fafb', '#f9fafb', rx=8, sw=0)
        text(x0 + 18, y + 52, ax, 22, 800, TXT); fit(ax, 22, 800, cw[0] - 24, 'platform axis')
        text(x0 + cw[0] + 18, y + 52, a, 21, 400, SUB); fit(a, 21, 400, cw[1] - 30, 'platform old')
        text(x0 + cw[0] + cw[1] + 18, y + 52, b, 21, 600, TXT); fit(b, 21, 600, cw[2] - 30, 'platform new')
    source_tag(x0, y0 + 70 + 5 * rh, S['dora'], sum(cw) - 8, 'platform source')
    # robot: the platform engineer and its new user
    rx0 = 1495; rh_ = 70 + 5 * rh - 8 + 0
    rect(rx0, y0, 365, rh_ + 56, pal['plat'][0], pal['plat'][0], rx=20, sw=0)
    robot(rx0 + 110, y0 + 250, 0.62, OLD, 'retro', 'happy', ('wrench',), face='right')
    robot(rx0 + 275, y0 + 270, 0.56, NEW, 'modern', 'happy', ('laptop',), flip=True)
    bubble(rx0 + 20, y0 + 26, 260, S['bubble'], rx0 + 110, y0 + 232, 22)
    # band
    rect(60, 800, 1800, 150, pal['plat'][0], pal['plat'][1], rx=20, sw=2)
    o.append(f'<path d="{star_path(130, 875, 32)}" fill="#facc15" stroke="{INK}" stroke-width="3" stroke-linejoin="round"/>')
    text(190, 862, S['band'][0], 30, 800, TXT)
    text(190, 908, S['band'][1], 30, 700, pal[NEW][1]); fit(S['band'][1], 30, 700, 1640, 'platform band')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide_defs(T, n):
    S = T['defs']; svg_open(n, S['title'])
    header(S['title'], S['sub'], NEW, 'defs')
    x0, y0, w, h, gap = 60, 168, 445, 318, 25
    for i, (name, src, d) in enumerate(S['cards']):
        x = x0 + i * (w + gap)
        key = NEW if i < 2 else 'out'
        bg, fg = pal[key]
        o.append(f'<g filter="url(#sh{n})">'); rect(x, y0, w, h, '#ffffff', fg, rx=16, sw=2.5); o.append('</g>')
        o.append(f'<rect x="{x}" y="{y0}" width="{w}" height="58" rx="16" fill="{bg}"/><rect x="{x}" y="{y0+44}" width="{w}" height="14" fill="{bg}"/>')
        o.append(f'<line x1="{x}" y1="{y0+58}" x2="{x+w}" y2="{y0+58}" stroke="{fg}" stroke-width="1.2"/>')
        o.append(f'<circle cx="{x+34}" cy="{y0+29}" r="17" fill="{fg}"/>')
        text(x + 34, y0 + 36, str(i + 1), 18, 700, '#ffffff', 'middle')
        text(x + 64, y0 + 38, name, 25, 800, fg); fit(name, 25, 800, w - 80, 'defs card')
        lines = wrap(d, 23, 500, w - 52)
        if len(lines) > 5: WARN.append(f'defs card {i+1}: {len(lines)} lines')
        for k, ln in enumerate(lines):
            text(x + 26, y0 + 100 + k * 33, ln, 23, 500, TXT)
        source_tag(x + 26, y0 + h - 46, src, w - 52, 'defs source')
    # robot: the agent itself
    rect(1495, y0, 365, h, pal[NEW][0], pal[NEW][0], rx=20, sw=0)
    robot(1610, y0 + 106, 0.53, NEW, 'modern', 'happy', ('laptop',))
    bubble(1688, y0 + 24, 160, S['bubble'], 1640, y0 + 120, 17)
    # ReAct: reason, act, observe, repeat
    ry = 512
    rect(60, ry, 1800, 440, '#ffffff', pal[NEW][1], rx=20, sw=2.5)
    text(100, ry + 58, S['react_title'], 30, 800, TXT); fit(S['react_title'], 30, 800, 1200, 'defs react')
    text(100, ry + 96, S['react_sub'], 21, 400, SUB); fit(S['react_sub'], 21, 400, 1200, 'defs react')
    tag = f'{SRC_WORD[0]}: {S["react_src"]}'
    source_tag(1820 - (est(tag, 14, 600) + 24), ry + 36, S['react_src'], 600, 'defs react source')
    nw, ng, nh = 296, 60, 176
    nx0 = 60 + (1800 - (5 * nw + 4 * ng)) / 2
    ny = ry + 140
    for i, (nm, role, ex, k) in enumerate(S['react']):
        x = nx0 + i * (nw + ng)
        bg, fg = pal[k]
        rect(x, ny, nw, nh, bg, fg, rx=16, sw=2.5)
        text(x + nw / 2, ny + 44, nm, 26, 800, fg, 'middle'); fit(nm, 26, 800, nw - 24, 'defs react node')
        text(x + nw / 2, ny + 76, role, 17, 600, SUB, 'middle', italic=True); fit(role, 17, 600, nw - 24, 'defs react node')
        o.append(f'<rect x="{x+12}" y="{ny+102}" width="{nw-24}" height="52" rx="10" fill="#ffffff" stroke="{fg}" stroke-width="1" opacity="0.95"/>')
        mono = not ex.startswith('«') and i in (2, 3)
        text(x + nw / 2, ny + 135, ex, 15 if mono else 17, 500, TXT, 'middle', font=MONO if mono else FONT)
        fit(ex, 15 if mono else 17, 500, nw - 34, 'defs react example', font=MONO if mono else FONT)
        if i < len(S['react']) - 1:
            arrow(x + nw + 6, ny + nh / 2, x + nw + ng - 8, ny + nh / 2, color=fg if i else pal[NEW][1], w=4, mid=f'ah{n}')
    # the loop: Observe goes back to Reason
    xr = nx0 + 1 * (nw + ng) + nw / 2; xo = nx0 + 3 * (nw + ng) + nw / 2; yb = ny + nh
    o.append(f'<path d="M{xo},{yb+4} L{xo},{yb+62} L{xr},{yb+62} L{xr},{yb+12}" fill="none" stroke="{pal[NEW][1]}" stroke-width="3.5" stroke-dasharray="9 6" marker-end="url(#ah{n})"/>')
    lw = est(S['react_loop'], 19, 600) + 32
    o.append(f'<rect x="{(xr+xo)/2 - lw/2}" y="{yb+45}" width="{lw}" height="34" rx="17" fill="#ffffff"/>')
    text((xr + xo) / 2, yb + 69, S['react_loop'], 19, 600, pal[NEW][1], 'middle'); fit(S['react_loop'], 19, 600, xo - xr - 40, 'defs react loop')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide_accel(T, n):
    """Between the classics and the new profiles: what AI does to the lifecycle and the company, and why the roles must move."""
    S = T['accel']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'out', 'accel')
    y0, h = 180, 430
    cols = [(60, 575), (660, 575)]
    for (x, w), (name, key, bullets, src) in zip(cols, S['cols']):
        bg, fg = pal[key]
        o.append(f'<g filter="url(#sh{n})">'); rect(x, y0, w, h, '#ffffff', fg, rx=16, sw=2.5); o.append('</g>')
        o.append(f'<rect x="{x}" y="{y0}" width="{w}" height="64" rx="16" fill="{bg}"/><rect x="{x}" y="{y0+48}" width="{w}" height="16" fill="{bg}"/>')
        o.append(f'<line x1="{x}" y1="{y0+64}" x2="{x+w}" y2="{y0+64}" stroke="{fg}" stroke-width="1.2"/>')
        text(x + 24, y0 + 42, name, 26, 800, fg); fit(name, 26, 800, w - 48, 'accel col')
        yy = y0 + 108
        for b in bullets:
            o.append(f'<circle cx="{x+30}" cy="{yy-7}" r="5" fill="{fg}"/>')
            lines = wrap(b, 21, 400, w - 70)
            if len(lines) > 2: WARN.append(f'accel bullet wraps to {len(lines)} lines: {b[:30]}')
            for k, ln in enumerate(lines[:2]):
                text(x + 48, yy + k * 28, ln, 21, 400, TXT)
            yy += 28 * 2 + 34
        if src:
            source_tag(x + 24, y0 + h - 46, src, w - 48, 'accel source')
    # accelerationism: a speedometer from months to hours, needle near the top end
    x, w = 1260, 600
    bg, fg = pal[NEW]
    rect(x, y0, w, h, bg, fg, rx=16, sw=2.5)
    text(x + 24, y0 + 46, S['acc_title'], 28, 800, fg); fit(S['acc_title'], 28, 800, w - 48, 'accel title')
    dl = wrap(S['acc_def'], 21, 600, w - 48)
    if len(dl) > 2: WARN.append('accel def wraps past 2 lines')
    for k, ln in enumerate(dl[:2]):
        text(x + 24, y0 + 84 + k * 28, ln, 21, 600, TXT)
    cx, cy, r = x + w / 2, y0 + 320, 130
    import math
    seg = ['#bfdbfe', '#93c5fd', '#60a5fa', '#2563eb']
    for i in range(4):
        a1, a2 = math.radians(180 - i * 45), math.radians(180 - (i + 1) * 45)
        p1 = (cx + r * math.cos(a1), cy - r * math.sin(a1)); p2 = (cx + r * math.cos(a2), cy - r * math.sin(a2))
        o.append(f'<path d="M{p1[0]:.1f},{p1[1]:.1f} A{r},{r} 0 0 1 {p2[0]:.1f},{p2[1]:.1f}" fill="none" stroke="{seg[i]}" stroke-width="30"/>')
        am = math.radians(180 - (i + 0.5) * 45)
        lx, ly = cx + (r + 44) * math.cos(am), cy - (r + 44) * math.sin(am) + 8
        anchor = 'end' if i == 0 else ('start' if i == 3 else 'middle')
        if i == 0: lx += 24
        if i == 3: lx -= 24
        text(lx, ly, S['gauge'][i], 19, 700, fg if i == 3 else SUB, anchor)
    an = math.radians(22)
    o.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + (r - 20) * math.cos(an):.1f}" y2="{cy - (r - 20) * math.sin(an):.1f}" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>')
    o.append(f'<circle cx="{cx}" cy="{cy}" r="13" fill="{INK}"/>')
    ql = wrap(S['acc_q'], 20, 700, w - 60)
    if len(ql) > 2: WARN.append('accel question wraps past 2 lines')
    for k, ln in enumerate(ql[:2]):
        text(cx, y0 + h - 22 - (len(ql[:2]) - 1 - k) * 28, ln, 20, 700, fg, 'middle')
    # why the classic roles have to change
    ry = 640
    text(60, ry + 26, S['roles_title'], 24, 800, TXT)
    cw, cg, ch = 435, 20, 270
    for i, (role, why, to) in enumerate(S['roles']):
        x = 60 + i * (cw + cg); yb = ry + 48
        o.append(f'<g filter="url(#sh{n})">'); rect(x, yb, cw, ch - 30, '#ffffff', '#d1d5db', rx=16, sw=2); o.append('</g>')
        text(x + 22, yb + 44, role, 24, 800, pal[OLD][1]); fit(role, 24, 800, cw - 44, 'accel role')
        wl = wrap(why, 20, 400, cw - 44)
        if len(wl) > 2: WARN.append(f'accel role {i+1}: pressure wraps to {len(wl)} lines')
        for k, ln in enumerate(wl[:2]):
            text(x + 22, yb + 82 + k * 27, ln, 20, 400, SUB)
        ac = pal[NEW][1]
        o.append(f'<path d="M{x+34},{yb+126} L{x+34},{yb+156} M{x+24},{yb+146} L{x+34},{yb+157} L{x+44},{yb+146}" fill="none" stroke="{ac}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
        tl = wrap(to, 21, 700, cw - 44)
        if len(tl) > 2: WARN.append(f'accel role {i+1}: direction wraps to {len(tl)} lines')
        for k, ln in enumerate(tl[:2]):
            text(x + 22, yb + 192 + k * 28, ln, 21, 700, pal[NEW][1])
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def slide_refs(T, n):
    S = T['refs']; svg_open(n, S['title'])
    header(S['title'], S['sub'], 'plat', 'refs')
    x0, y0, w, h, gx, gy = 60, 176, 586, 386, 21, 22
    for i, (org, items) in enumerate(S['groups']):
        x = x0 + (i % 3) * (w + gx); y = y0 + (i // 3) * (h + gy)
        bg, fg = pal['plat']
        rect(x, y, w, h, '#ffffff', '#d1d5db', rx=14, sw=1.5)
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="56" rx="14" fill="{bg}"/><rect x="{x}" y="{y+42}" width="{w}" height="14" fill="{bg}"/>')
        o.append(f'<circle cx="{x+30}" cy="{y+28}" r="16" fill="{fg}"/>')
        text(x + 30, y + 34, str(i + 1), 16, 700, '#ffffff', 'middle')
        text(x + 58, y + 37, org, 24, 800, TXT)
        yy = y + 96
        step = 76 if len(items) <= 4 else (h - 96 - 56) // (len(items) - 1)
        for title, shown, url in items:
            text(x + 24, yy, title, 19, 700, TXT); fit(title, 19, 700, w - 48, f'refs {org}')
            o.append(f'<a href="{e(url)}" target="_blank">')
            text(x + 24, yy + 28, shown, 15, 500, pal[NEW][1], font=MONO); fit(shown, 15, 500, w - 48, f'refs {org} url', font=MONO)
            o.append('</a>')
            yy += step
        if yy - step + 40 > y + h: WARN.append(f'refs {org}: card overflows')
    footer(T, n)
    o.append('</svg>'); return '\n'.join(o)

def build_svgs(T):
    SRC_WORD[0] = T['src_word']
    licence = render_imported(T)
    return [slide_cover(T), slide_cv(T, 2), slide_defs(T, 3),
            profiles(T, OLD, 4, ('retro', 'happy', ('wrench', 'pager')), 's2'),
            slide_accel(T, 5),
            profiles(T, NEW, 6, ('modern', 'happy', ('clipboard', 'headset')), 's3'),
            slide4(T, 7), slide_sdlc(T, 8), slide_devops(T, 9), slide_platform(T, 10), slide5(T, 11), slide6(T, 12),
            slide_refs(T, 13), licence]

# ---------------------------------------------------------------- html
CSS = """
*{box-sizing:border-box}html,body{margin:0;background:#0f172a;color:#e5e7eb;font-family:Inter,'Segoe UI',Arial,sans-serif}
.slide{display:flex;flex-direction:column;align-items:center;margin:24px auto;width:min(100vw - 32px,1600px)}
.slide svg{display:block;width:100%;height:auto;background:#fff;border-radius:6px;box-shadow:0 10px 40px rgba(0,0,0,.4)}
.notes{max-width:1200px;margin:12px 16px;color:#cbd5e1;font-size:15px;line-height:1.5}
.js .slide{display:none;position:fixed;inset:0;margin:0;width:auto;justify-content:center}
.js .slide.active{display:flex}
.js .slide svg{width:min(100vw,calc(100vh * 16 / 9));border-radius:0;box-shadow:none}
.js .notes{display:none}
.js.show-notes .slide.active{justify-content:flex-start}
.js.show-notes .slide.active svg{flex:1 1 0;min-height:0;width:auto;max-width:100vw}
.js.show-notes .slide.active .notes{display:block;flex:0 0 auto;max-height:40vh;overflow:auto;margin:0;padding:16px 24px;max-width:none;width:100%;background:#0f172a;font-size:18px}
#hint{position:fixed;right:12px;top:10px;font:12px 'JetBrains Mono',monospace;color:#64748b;display:none;transition:opacity 1s}
.js #hint{display:block}
@media print{@page{size:16in 9in;margin:0}html,body{background:#fff}#hint,.js #hint{display:none!important}
 .slide,.js .slide{display:block!important;position:static;width:16in;height:9in;margin:0;page-break-after:always;break-after:page}
 .slide:last-of-type{page-break-after:auto;break-after:auto}
 .slide svg,.js .slide svg{width:16in;height:9in;box-shadow:none;border-radius:0}.notes,.js .notes{display:none!important}}
"""
JS = """
(function(){var d=document.documentElement;d.classList.add('js');
var s=[].slice.call(document.querySelectorAll('.slide'));var i=0;
function go(n){i=Math.max(0,Math.min(s.length-1,n));s.forEach(function(x,k){x.classList.toggle('active',k===i)});history.replaceState(null,'','#'+(i+1))}
var h=parseInt(location.hash.slice(1),10);go(isNaN(h)?0:h-1);setTimeout(function(){var t=document.getElementById('hint');if(t)t.style.opacity=0},4000);
document.addEventListener('keydown',function(ev){var k=ev.key;
 if(k==='ArrowRight'||k===' '||k==='PageDown'){go(i+1);ev.preventDefault()}
 else if(k==='ArrowLeft'||k==='PageUp'){go(i-1);ev.preventDefault()}
 else if(k==='Home'){go(0)}else if(k==='End'){go(s.length-1)}
 else if(k==='n'||k==='N'){d.classList.toggle('show-notes')}
 else if(k==='f'||k==='F'){if(!document.fullscreenElement){d.requestFullscreen&&d.requestFullscreen()}else{document.exitFullscreen()}}});
document.addEventListener('click',function(ev){if(ev.target.closest('.notes')||ev.target.closest('a'))return;go(ev.clientX>innerWidth/2?i+1:i-1)});
window.addEventListener('hashchange',function(){var n=parseInt(location.hash.slice(1),10);if(!isNaN(n)&&n-1!==i)go(n-1)});
})();
"""

def build_html(T, svgs):
    hint = '← → · N notas · F pantalla completa · P imprimir' if T['lang'] == 'es' else '← → · N notes · F fullscreen · P print'
    parts = [f'<!doctype html>\n<html lang="{T["lang"]}">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
             f'<title>{e(T["deck"])}</title>\n<style>{CSS}</style>\n</head>\n<body>\n<main>']
    for n, (svg, note) in enumerate(zip(svgs, T['notes']), 1):
        parts.append(f'<section class="slide" id="s{n}">\n{svg}\n<aside class="notes"><p>{e(note)}</p></aside>\n</section>')
    parts.append(f'</main>\n<div id="hint">{e(hint)}</div>\n<script>{JS}</script>\n</body>\n</html>\n')
    return '\n'.join(parts)

# ---------------------------------------------------------------- pptx
RENDER_JS = r"""
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const jobs = JSON.parse(process.argv[2]);
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2 });
  for (const [src, dst] of jobs) {
    const svg = fs.readFileSync(src, 'utf8');
    await p.setContent('<html><body style="margin:0">' + svg + '</body></html>');
    await p.evaluate(() => document.fonts.ready);
    const opts = { path: dst, clip: { x: 0, y: 0, width: 1920, height: 1080 } };
    if (dst.endsWith('.jpg')) { opts.type = 'jpeg'; opts.quality = 90; }
    await p.screenshot(opts);
  }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""

def build_pptx(T, svg_paths, out):
    from pptx import Presentation
    from pptx.util import Emu
    tmp = tempfile.mkdtemp()
    js = os.path.join(tmp, 'render.js')
    open(js, 'w').write(RENDER_JS)
    # Slides that carry a photo or a rendered page compress far better as JPEG; drawn slides stay PNG.
    pngs = [os.path.join(tmp, f'{i:02d}.' + ('jpg' if '<image ' in open(sp).read() else 'png')) for i, sp in enumerate(svg_paths, 1)]
    subprocess.run(['node', js, json.dumps(list(zip(svg_paths, pngs)))], check=True)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)   # 16:9, 13.333 x 7.5 in
    blank = prs.slide_layouts[6]
    for png, note in zip(pngs, T['notes']):
        s = prs.slides.add_slide(blank)
        s.shapes.add_picture(png, 0, 0, prs.slide_width, prs.slide_height)
        s.notes_slide.notes_text_frame.text = note
    cp = prs.core_properties
    cp.title = T['deck']; cp.author = ''; cp.last_modified_by = ''; cp.language = T['lang']
    cp.comments = ''; cp.subject = ''; cp.keywords = ''
    prs.save(out)
    return len(pngs)

PDF_JS = r"""
const { chromium } = require('playwright');
(async () => {
  const [src, dst] = process.argv.slice(2);
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.goto('file://' + src);
  await p.evaluate(() => document.fonts.ready);
  await p.emulateMedia({ media: 'print' });
  await p.pdf({ path: dst, width: '16in', height: '9in', printBackground: true, preferCSSPageSize: true });
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""

def build_pdf(html_path, out):
    import re
    js = os.path.join(tempfile.mkdtemp(), 'pdf.js')
    open(js, 'w').write(PDF_JS)
    subprocess.run(['node', js, html_path, out], check=True)
    # A PDF with no pages reports success and proves nothing.
    pages = len(re.findall(rb'/Type\s*/Page[^s]', open(out, 'rb').read()))
    return pages

# ---------------------------------------------------------------- main
def main():
    global SEASON
    want_pptx = not ({'--no-pptx', '--no-raster'} & set(sys.argv))
    if '--season' in sys.argv:
        i = sys.argv.index('--season')
        SEASON = sys.argv[i + 1] if i + 1 < len(sys.argv) else ''
        if SEASON not in ('xmas', 'plain'): sys.exit('--season takes xmas or plain')
    built = 0
    for lang, T in TEXT.items():
        d = os.path.join(HERE, lang); sd = os.path.join(d, 'slides')
        os.makedirs(sd, exist_ok=True)
        svgs = build_svgs(T)
        assert len(svgs) == len(T['notes']) == TOTAL
        paths = []
        for n, svg in enumerate(svgs, 1):
            p = os.path.join(sd, f'{n:02d}.svg'); open(p, 'w').write(svg + '\n'); paths.append(p)
        html = os.path.join(d, f'{NAME}.html')
        open(html, 'w').write(build_html(T, svgs))
        if want_pptx:
            k = build_pptx(T, paths, os.path.join(d, f'{NAME}.pptx'))
            assert k == TOTAL
            k = build_pdf(html, os.path.join(d, f'{NAME}.pdf'))
            if k != TOTAL: sys.exit(f'{lang} pdf: {k} pages, expected {TOTAL}')
        print(f'built {lang}: {TOTAL} slides' + (' + pptx + pdf' if want_pptx else ''))
        built += 1
    for w in WARN:
        print('WARN', w, file=sys.stderr)
    for m in sorted(MISSING_ROBOTS):
        print('NOTE robot still drawn as a vector:', m, file=sys.stderr)
    # A build that built nothing proves nothing.
    if built != 2: sys.exit('expected 2 languages')
    if WARN: sys.exit(f'{len(WARN)} text-fit warnings')

if __name__ == '__main__':
    main()
